"""PPM v1 pipeline and economic report generator."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import re
import sys
import tempfile
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import median, quantiles

try:
    from PIL import Image as _PILImage
except ImportError:
    _PILImage = None

from acceptance import BrowserSession, GATES, PROFILE_KEYS, SVG, evaluate_bytes
from svg_v1 import ROLE_ID_SET, URL_GRAD_RE, _serialize_svg, check_html

FIELDS = ('input', 'cache_read', 'cache_write', 'output')
LEVELS = ('gallery', 'low', 'medium', 'high')
GROUP = ('model', 'harness', 'effort')
# A double hyphen cannot appear in a GitHub username. Keep the existing
# two-part directory layout so release and preview paths stay compatible.
ANON_ID = re.compile(r'anon--[0-9a-f]{16}')
ANON_AUTHOR = '匿名'
_ARCHIVE_REASONS = frozenset({'验收未全过', '未完成浏览器终审', '验收引擎异常'})
_ENGINE_FILES = ('svg_v1.py', 'render_probe.py', 'acceptance.py', 'requirements.txt')
_CACHE_VERSION = 1
_PNG_SIG = b'\x89PNG\r\n\x1a\n'
STRIP_MANIFEST_NAME = '.ppm-strip-keys.json'


def _is_repo_scripts_dir(base):
    return (
        base.name == 'scripts'
        and (base.parent / 'submissions').is_dir()
        and (base.parent / 'docs').is_dir()
    )


def _resolve_engine_file(base, rel):
    direct = base / rel
    if direct.is_file():
        return direct
    if rel == 'requirements.txt':
        if _is_repo_scripts_dir(base):
            parent_req = base.parent / rel
            if parent_req.is_file():
                return parent_req
    else:
        in_scripts = base / 'scripts' / rel
        if in_scripts.is_file():
            return in_scripts
    return direct


def engine_fingerprint(root=None):
    """Return a SHA-256 fingerprint of the evaluation engine files."""
    base = Path(root).resolve() if root is not None else Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for rel in _ENGINE_FILES:
        digest.update(rel.encode('ascii') + b'\0')
        path = _resolve_engine_file(base, rel)
        if path.is_file():
            data = path.read_bytes()
            digest.update(len(data).to_bytes(8, 'big'))
            digest.update(data)
        else:
            digest.update(b'MISSING\0')
    return digest.hexdigest()


def eval_cache_key(raw, fingerprint=None):
    """Content-addressed cache key for raw pelican HTML bytes under the current engine."""
    fp = fingerprint if fingerprint is not None else engine_fingerprint()
    raw_sha = hashlib.sha256(raw).hexdigest()
    return f'{fp[:16]}_{raw_sha}'


def _is_cacheable_result(eval_status, checks, profile):
    try:
        if eval_status not in ('pass', 'fail'):
            return False
        if not isinstance(checks, dict) or set(checks.keys()) != set(GATES):
            return False
        if not all(v is None or (isinstance(v, str) and bool(v)) for v in checks.values()):
            return False
        if (eval_status == 'pass') != all(v is None for v in checks.values()):
            return False
        if not isinstance(profile, dict) or set(profile.keys()) != set(PROFILE_KEYS):
            return False
        for k, v in profile.items():
            if v is None:
                continue
            if k == 'eval_ms':
                if isinstance(v, bool) or not isinstance(v, int) or v < 0:
                    return False
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                return False
            if not math.isfinite(v):
                return False
        return True
    except (TypeError, ValueError, OverflowError):
        return False


def _has_nonempty_file(path):
    try:
        return path.is_file() and not path.is_symlink() and path.stat().st_size > 0
    except OSError:
        return False


def is_valid_strip_png_bytes(data):
    """Verify bytes represent a complete, decodable PNG image."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < len(_PNG_SIG) or not data.startswith(_PNG_SIG):
        return False
    if _PILImage is not None:
        try:
            with _PILImage.open(io.BytesIO(data)) as im:
                if im.format != 'PNG':
                    return False
                im.load()
                if im.width <= 0 or im.height <= 0:
                    return False
        except Exception:
            return False
    return True


def read_valid_strip_png(path):
    """Return raw PNG bytes if path is a regular, non-symlink, decodable PNG file, else None."""
    try:
        p = Path(path)
        if not p.is_file() or p.is_symlink() or p.stat().st_size < len(_PNG_SIG):
            return None
        data = p.read_bytes()
    except OSError:
        return None
    return data if is_valid_strip_png_bytes(data) else None


def _has_valid_strip_file(path):
    return read_valid_strip_png(path) is not None


def _atomic_write_bytes(target, data):
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='wb',
            dir=target.parent,
            prefix=f'.{target.name}.',
            suffix='.tmp',
            delete=False,
        ) as f:
            tmp_path = Path(f.name)
            f.write(data)
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def _load_eval_cache(cache_dir, key):
    path = cache_dir / f'{key}.json'
    if not _has_nonempty_file(path):
        return None
    try:
        data = json.loads(path.read_text(encoding='utf8'))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get('version') != _CACHE_VERSION:
        return None
    status = data.get('status')
    checks = data.get('checks')
    profile = data.get('profile')
    strip_sha256 = data.get('strip_sha256')
    if strip_sha256 is not None and (
        not isinstance(strip_sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', strip_sha256)
    ):
        return None
    if not _is_cacheable_result(status, checks, profile):
        return None
    return {
        'status': status,
        'checks': {g: checks[g] for g in GATES},
        'profile': {k: profile[k] for k in PROFILE_KEYS},
        'strip_sha256': strip_sha256,
    }


def _save_eval_cache(cache_dir, key, eval_status, checks, profile, strip_bytes=None):
    if not _is_cacheable_result(eval_status, checks, profile):
        return
    ordered_checks = {g: checks[g] for g in GATES}
    ordered_profile = {k: profile[k] for k in PROFILE_KEYS}
    valid_strip = strip_bytes if (strip_bytes is not None and is_valid_strip_png_bytes(strip_bytes)) else None
    strip_sha256 = hashlib.sha256(valid_strip).hexdigest() if valid_strip is not None else None
    record = {
        'version': _CACHE_VERSION,
        'status': eval_status,
        'checks': ordered_checks,
        'profile': ordered_profile,
    }
    if strip_sha256 is not None:
        record['strip_sha256'] = strip_sha256
    payload = json.dumps(
        record,
        ensure_ascii=False,
        allow_nan=False,
    ).encode('utf8')
    try:
        if valid_strip is not None:
            _atomic_write_bytes(cache_dir / f'{key}_strip.png', valid_strip)
        _atomic_write_bytes(cache_dir / f'{key}.json', payload)
    except OSError:
        pass


def require(ok, message):
    if not ok:
        raise ValueError(message)


class _SkipError(ValueError):
    def __init__(self, message, **meta):
        super().__init__(message)
        self.meta = meta


def _get(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def passed_gates(entry):
    """Return True iff the submission passed all 9 hard acceptance gates."""
    status = entry.get('evaluation_status')
    if status is not None and status != 'pass':
        return False
    checks = entry.get('checks')
    if checks is not None:
        if not checks or any(v is not None for v in checks.values()):
            return False
    reasons = entry.get('reasons') or ()
    if any(r in _ARCHIVE_REASONS for r in reasons):
        return False
    if status is None and checks is None:
        if entry.get('qualified'):
            return True
        if reasons and all(r not in _ARCHIVE_REASONS for r in reasons):
            return True
        usage = entry.get('usage') or {}
        if entry.get('setup') != 'clean' or None in usage.values():
            return True
        return False
    return True


def named_authors(entries):
    return len({s['author'] for s in entries if s['author'] != ANON_AUTHOR})


def public_art(svg):
    """Rebuild the already validated tree without author-supplied free text."""
    # Only count retained gradients. A removed description must not shift IDs
    # on a second pass or defeat duplicate detection.
    gradient_tags = (SVG + 'linearGradient', SVG + 'radialGradient')
    gradients = {node.attrib['id']: f'gradient{index}' for index, node in
                 enumerate(n for n in svg.iter() if n.tag in gradient_tags)}
    for node in svg.iter():
        node[:] = [child for child in node if child.tag != SVG + 'desc']
        for key in ('aria-label', 'role'):
            node.attrib.pop(key, None)
        identifier = node.get('id')
        if identifier in gradients:
            node.set('id', gradients[identifier])
        elif identifier not in ROLE_ID_SET:
            node.attrib.pop('id', None)
        for attr in ('fill', 'stroke'):
            match = URL_GRAD_RE.fullmatch(node.get(attr, ''))
            if match:
                node.set(attr, 'url(#' + gradients[match[1]] + ')')
        node.attrib = dict(sorted(node.attrib.items()))
    return (b'<!doctype html><html><body style="margin:0">' +
            _serialize_svg(svg) + b'</body></html>\n')


UNIDENTIFIED_MODELS = {'unknown', 'anonymous'}


def model_id(value):
    require(value is None or isinstance(value, str), 'model')
    parts = (value or '').replace('\\', '/').split('/')
    name = next((part.strip().lower() for part in reversed(parts) if part.strip()), 'unknown')
    require(re.fullmatch(r'[a-z0-9][a-z0-9.+_:-]{0,95}', name), 'model')
    return name


def public_metadata(meta):
    require(isinstance(meta, dict), 'metadata')
    meta = dict(meta, model=model_id(meta.get('model')))
    return (json.dumps(meta, ensure_ascii=True, sort_keys=True, indent=2) + '\n').encode('ascii')


def _validate_entries(folder):
    seen = set()
    # Keep the historical raw duplicate rule for ordinary submissions. An
    # anonymous relay also compares sanitized works in either arrival order.
    public_seen = {}
    validated = []
    for d in sorted(folder.iterdir()):
        if d.name == '.gitkeep' and not d.is_symlink():
            continue
        require(
            not d.is_symlink()
            and d.is_dir()
            and re.fullmatch(r'[a-z0-9-]{1,39}_[0-9]{8}T[0-9]{6}Z', d.name),
            d,
        )
        require(
            {p.name for p in d.iterdir()} == {'pelican.html', 'metadata.json'}
            and all(p.is_file() and not p.is_symlink() for p in d.iterdir()),
            d,
        )
        author, stamp = d.name.split('_')
        anonymous = ANON_ID.fullmatch(author) is not None
        require('--' not in author or anonymous, 'invalid anonymous ID')
        if anonymous:
            author = ANON_AUTHOR
        dt.datetime.strptime(stamp, '%Y%m%dT%H%M%SZ')
        raw = (d / 'pelican.html').read_bytes()
        svg = check_html(raw)
        digest = hashlib.sha256(raw.strip()).hexdigest()
        require(digest not in seen, 'duplicate HTML')
        seen.add(digest)
        public = public_art(svg)
        public_digest = hashlib.sha256(public).digest()
        if public_digest in public_seen:
            require(not (anonymous or public_seen[public_digest]), 'duplicate HTML after anonymization')
        public_seen[public_digest] = anonymous
        if anonymous:
            require(raw.replace(b'\r\n', b'\n') == public, 'anonymous HTML must be prepared with scripts/relay.py')
        path = d / 'metadata.json'
        require(path.stat().st_size <= 4096, d)
        m = json.loads(path.read_text(encoding='utf8'))
        if anonymous:
            require(path.read_bytes().replace(b'\r\n', b'\n') == public_metadata(m),
                    'anonymous metadata must be prepared with scripts/relay.py')
        require(isinstance(m, dict), d)
        m['model'] = model_id(m.get('model'))
        require(
            set(m) == {*GROUP, 'version', 'setup', 'duration_ms', 'usage', 'spec'}
            and m['spec'] == 'v1',
            d,
        )
        for k in ('harness', 'effort', 'version'):
            require(
                isinstance(m[k], str)
                and re.fullmatch(r'[a-z0-9][a-z0-9.+_-]{0,95}', m[k]),
                k,
            )
        require(m['setup'] in ('clean', 'custom'), 'setup')
        require(
            m['duration_ms'] is None
            or (type(m['duration_ms']) is int and 0 < m['duration_ms'] < 10**12),
            d,
        )
        u = m['usage']
        require(
            isinstance(u, dict)
            and set(u) == set(FIELDS)
            and all(
                x is None or (type(x) is int and 0 <= x < 10**12)
                for x in u.values()
            )
            and u['output'] != 0,
            d,
        )
        validated.append((author, d.name, raw, m))
    return validated


def samples(folder, *, browser=True, preview_dir=None, session=None, evaluate_samples=None, cache_dir=None):
    """Validate and evaluate all submissions in folder using one shared BrowserSession."""
    validated = _validate_entries(Path(folder))
    targets = [
        item for item in validated
        if evaluate_samples is None or item[1] in evaluate_samples
    ]
    if not targets:
        return

    preview_path = Path(preview_dir) if preview_dir is not None else None
    cache_path = Path(cache_dir).expanduser() if cache_dir else None
    allow_unpinned = os.environ.get('PPM_ALLOW_UNPINNED_BROWSER', '').strip().lower() in ('1', 'true', 'yes')
    use_cache = bool(browser and cache_path is not None and not allow_unpinned)
    fp = engine_fingerprint() if (use_cache or (browser and preview_path is not None and not allow_unpinned)) else None
    strip_manifest = {}
    invalidated_strips = set()

    prepared = []
    for author, name, raw, m in targets:
        key = eval_cache_key(raw, fp) if fp is not None else None
        cached = None
        if use_cache:
            entry_cache = _load_eval_cache(cache_path, key)
            if entry_cache is not None:
                if preview_path is None:
                    cached = entry_cache
                else:
                    cached_strip_bytes = read_valid_strip_png(cache_path / f'{key}_strip.png')
                    expected_sha = entry_cache.get('strip_sha256')
                    if (
                        cached_strip_bytes is not None
                        and expected_sha is not None
                        and hashlib.sha256(cached_strip_bytes).hexdigest() == expected_sha
                    ):
                        try:
                            _atomic_write_bytes(preview_path / f'{name}_strip.png', cached_strip_bytes)
                            strip_manifest[name] = {'key': key, 'strip_sha256': expected_sha}
                            cached = entry_cache
                        except OSError:
                            cached = None
        prepared.append((author, name, raw, m, key, cached))

    needs_browser = browser and any(cached is None for *_, cached in prepared)

    def _build_entry(author, name, m, eval_status, checks, profile):
        if eval_status is None:
            eval_status = (
                'pass'
                if checks and len(checks) == len(GATES) and all(v is None for v in checks.values())
                else 'fail'
            )
        gates_ok = (
            eval_status == 'pass'
            and len(checks) == len(GATES)
            and all(v is None for v in checks.values())
        )
        reasons = []
        if eval_status == 'infra_error':
            reasons.append('验收引擎异常')
        elif eval_status == 'preflight_only':
            reasons.append('未完成浏览器终审')
        elif not gates_ok:
            reasons.append('验收未全过')
        u = m['usage']
        if (
            None in u.values()
            or m['duration_ms'] is None
            or not sum(u[k] or 0 for k in FIELDS[:3])
        ):
            reasons.append('计量不完整')
        if m['model'] in UNIDENTIFIED_MODELS:
            reasons.append('型号未知或已隐藏')
        if m['setup'] != 'clean':
            reasons.append('非纯净环境')
        return dict(
            m,
            author=author,
            sample=name,
            checks=checks,
            profile=profile,
            evaluation_status=eval_status,
            reasons=reasons,
            qualified=(gates_ok and not reasons),
        )

    def _run_with_session(active_session):
        for author, name, raw, m, key, cached in prepared:
            if cached is not None:
                yield _build_entry(
                    author, name, m,
                    cached['status'], dict(cached['checks']), dict(cached['profile']),
                )
                continue
            if browser and (use_cache or preview_path is not None):
                if preview_path is not None:
                    invalidated_strips.add(name)
                    try:
                        (preview_path / f'{name}_strip.png').unlink(missing_ok=True)
                    except OSError:
                        pass
                with tempfile.TemporaryDirectory() as tmp_prev:
                    tmp_prev_path = Path(tmp_prev)
                    res = evaluate_bytes(
                        raw,
                        browser=browser,
                        preview_dir=tmp_prev_path,
                        sample_id=name,
                        session=active_session,
                    )
                    checks = dict(_get(res, 'checks') or {})
                    profile = dict(_get(res, 'profile') or {})
                    eval_status = _get(res, 'status')
                    tmp_strip = tmp_prev_path / f'{name}_strip.png'
                    raw_strip = tmp_strip.read_bytes() if _has_nonempty_file(tmp_strip) else None
                    valid_strip = raw_strip if (raw_strip is not None and is_valid_strip_png_bytes(raw_strip)) else None
                    cacheable = _is_cacheable_result(eval_status, checks, profile)
                    if use_cache and cacheable:
                        _save_eval_cache(cache_path, key, eval_status, checks, profile, strip_bytes=valid_strip)
                    if preview_path is not None and raw_strip is not None and eval_status in ('pass', 'fail'):
                        try:
                            _atomic_write_bytes(preview_path / f'{name}_strip.png', raw_strip)
                            if not allow_unpinned and key is not None and cacheable and valid_strip is not None:
                                strip_manifest[name] = {
                                    'key': key,
                                    'strip_sha256': hashlib.sha256(valid_strip).hexdigest(),
                                }
                                invalidated_strips.discard(name)
                        except OSError:
                            pass
            else:
                res = evaluate_bytes(
                    raw,
                    browser=browser,
                    preview_dir=preview_path,
                    sample_id=name,
                    session=active_session,
                )
                checks = dict(_get(res, 'checks') or {})
                profile = dict(_get(res, 'profile') or {})
                eval_status = _get(res, 'status')
            yield _build_entry(author, name, m, eval_status, checks, profile)

    try:
        if needs_browser and session is None:
            with BrowserSession() as shared_session:
                yield from _run_with_session(shared_session)
        else:
            yield from _run_with_session(session)
    finally:
        if preview_path is not None and (strip_manifest or invalidated_strips):
            manifest_path = preview_path / STRIP_MANIFEST_NAME
            existing = {}
            try:
                if _has_nonempty_file(manifest_path):
                    loaded = json.loads(manifest_path.read_text(encoding='utf8'))
                    if isinstance(loaded, dict):
                        for k, v in loaded.items():
                            if (
                                isinstance(k, str)
                                and isinstance(v, dict)
                                and isinstance(v.get('key'), str)
                                and isinstance(v.get('strip_sha256'), str)
                            ):
                                existing[k] = {'key': v['key'], 'strip_sha256': v['strip_sha256']}
            except (OSError, ValueError, TypeError):
                existing = {}
            for name in invalidated_strips:
                existing.pop(name, None)
            existing.update(strip_manifest)
            try:
                if existing:
                    _atomic_write_bytes(
                        manifest_path,
                        json.dumps(existing, ensure_ascii=True, sort_keys=True).encode('ascii'),
                    )
                else:
                    manifest_path.unlink(missing_ok=True)
            except OSError:
                pass


def mix(c, name):
    x = c[name + 'TokenMix']
    a = (x.get('input', 0), x['cache'], x.get('cacheWrite', 0), x['output'])
    require(math.isclose(sum(a), 1) and min(a) >= 0, name)
    return a


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


_NUM = r'([\d.]+)'
_TIER_PRICES = re.compile(
    rf'≤\w+ 档 cached \${_NUM}/in \${_NUM}/out \${_NUM}、写 \${_NUM}/5m；'
    rf'>\w+ 档 [\d.]+×（cached \${_NUM}/in \${_NUM}/out \${_NUM}、写 \${_NUM}/5m）'
)
_TIER_BLEND = re.compile(
    rf'≤\w+ 档 \${_NUM}（cached {_NUM}/写5m {_NUM}/out {_NUM}）×{_NUM}%'
    rf'＋>\w+ 档 \${_NUM}（cached {_NUM}/写5m {_NUM}/out {_NUM}）×{_NUM}%'
)


def _tiered_weights(row, load):
    """Return the base tier of a two-tier list price, or None unless verified.

    Tiers may only be merged when every price scales by the same factor, so
    that the relative weights do not depend on how usage splits between them.
    """
    prices = _TIER_PRICES.search(row.get('source') or '')
    blend = _TIER_BLEND.search(row['decision_note'])
    if not prices or not blend:
        return None
    n = [Fraction(v) for v in prices.groups()]
    b = [Fraction(v) for v in blend.groups()]
    tiers, total, shares = [], Fraction(0), Fraction(0)
    for i in (0, 1):
        read, inp, out, write = n[4 * i:4 * i + 4]
        unit, *noted, share = b[5 * i:5 * i + 5]
        weights = (inp, read, write, out)
        if min(weights) <= 0 or share <= 0 or noted != [read, write, out]:
            return None
        if not math.isclose(float(dot(load, weights)), float(unit), rel_tol=1e-5, abs_tol=1e-8):
            return None
        tiers.append(weights)
        total += unit * share / 100
        shares += share
    base, upper = tiers
    if shares != 100 or any(u * base[3] != v * upper[3] for u, v in zip(upper, base, strict=True)):
        return None
    if not math.isclose(float(total), float(row['real_usd_per_mtok']), rel_tol=1e-5, abs_tol=1e-8):
        return None
    return base


_CLAUDE_PARITY_PAIRS = (
    ('claude-opus-5.6', 'claude-opus-5.5'),
    ('claude-sonnet-5.6', 'claude-sonnet-5.5'),
)
_CLAUDE_PARITY_ANCHOR_PLAN = 'claude_pro'
_CLAUDE_PARITY_TARGETS = ('claude_max_5x', 'claude_max_20x', 'claude_team')


def _positive_fraction(value):
    text = str(value or '').strip()
    if not text:
        return None
    try:
        as_float = float(text)
    except (ValueError, TypeError, OverflowError):
        return None
    if not (0 < as_float < math.inf):
        return None
    try:
        num = Fraction(text)
    except (ValueError, TypeError, ZeroDivisionError):
        return None
    return num if num > 0 else None


def _valid_parity_plan(plan, conventions):
    workload = plan.get('workload')
    if (
        plan.get('unmetered')
        or plan.get('promo_until')
        or plan.get('confidence') not in LEVELS[1:]
        or not isinstance(workload, str)
        or not workload
        or workload + 'TokenMix' not in conventions
    ):
        return None
    quota = _positive_fraction(plan.get('monthly_tokens'))
    fee = _positive_fraction(plan.get('price_usd'))
    if quota is None or fee is None:
        return None
    return quota, fee


def _derive_claude_parity_plans(conventions, plans, parity_prices, parity_blocked):
    """Fill missing official Claude 5.6 plans 1:1 from 5.5 when upstream proves claude_pro parity.

    Only applies when upstream adopts identical complete four-part metered prices (with no
    extra/tiered/unverified metered rows) and identical valid claude_pro quotas/fees for 5.6
    and 5.5. Automatically yields to any upstream row for the same plan_id, and never
    extrapolates to third-party subscription pools.
    """
    for target_model, base_model in _CLAUDE_PARITY_PAIRS:
        if target_model in parity_blocked or base_model in parity_blocked:
            continue
        target_prices = parity_prices.get(target_model, set())
        base_prices = parity_prices.get(base_model, set())
        if len(target_prices) != 1 or len(base_prices) != 1:
            continue
        target_wf, = target_prices
        base_wf, = base_prices
        if target_wf != base_wf:
            continue

        target_anchors = [
            p for p in plans.get(target_model, ())
            if p.get('plan_id') == _CLAUDE_PARITY_ANCHOR_PLAN
        ]
        base_anchors = [
            p for p in plans.get(base_model, ())
            if p.get('plan_id') == _CLAUDE_PARITY_ANCHOR_PLAN
        ]
        if len(target_anchors) != 1 or len(base_anchors) != 1:
            continue
        target_anchor, base_anchor = target_anchors[0], base_anchors[0]
        if target_anchor.get('workload') != base_anchor.get('workload'):
            continue
        target_vals = _valid_parity_plan(target_anchor, conventions)
        base_vals = _valid_parity_plan(base_anchor, conventions)
        if not target_vals or target_vals != base_vals:
            continue

        existing_ids = {p.get('plan_id') for p in plans.get(target_model, ())}
        anchor_workload = base_anchor['workload']
        for plan_id in _CLAUDE_PARITY_TARGETS:
            if plan_id in existing_ids:
                continue
            base_matches = [
                p for p in plans.get(base_model, ())
                if p.get('plan_id') == plan_id
            ]
            if len(base_matches) != 1:
                continue
            base_plan = base_matches[0]
            if (
                base_plan.get('workload') != anchor_workload
                or _valid_parity_plan(base_plan, conventions) is None
            ):
                continue
            derived = dict(base_plan)
            derived.pop('_rate', None)
            derived.pop('_rate_error', None)
            derived['served_model'] = target_model
            derived['confidence'] = 'low'
            derived['_quota_derived'] = (
                f'额度派生：按上游 {_CLAUDE_PARITY_ANCHOR_PLAN} 的 {base_model} 1:1 关系临时派生（待上游补充该档实测）'
            )
            plans[target_model].append(derived)


def upstream(root):
    from plan_rates import supplement

    data = root / 'data'
    c = json.loads((data / 'conventions.json').read_text(encoding='utf8'))
    with (data / 'adopted.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    by_ratio = defaultdict(dict)
    parity_prices = defaultdict(set)
    parity_blocked = set()
    metered_models = set()
    plans = defaultdict(list)
    for r in rows:
        model = r['served_model']
        if r['billing'] == 'subscription':
            r.pop('_rate', None)
            r.pop('_rate_error', None)
            r.pop('_quota_derived', None)
            plans[model].append(r)
        elif r['billing'] == 'metered':
            metered_models.add(model)
            note = r['decision_note']
            match = (
                re.match(
                    r'标价 cached ([\d.]+)/in ([\d.]+)/out ([\d.]+)(?:、缓存写\(5m\) \$([\d.]+))? ×',
                    note,
                )
                or re.search(
                    r'官方美元标价 cached/input/output=\$([\d.]+)/\$([\d.]+)/\$([\d.]+)(?:、缓存写\(5m\) \$([\d.]+))?',
                    note,
                )
            )
            if r['workload'] + 'TokenMix' not in c or r['confidence'] not in LEVELS[1:]:
                parity_blocked.add(model)
                continue
            groups = match.groups() if match else None
            if groups and '缓存写' in note and not groups[3]:
                parity_blocked.add(model)
                continue
            try:
                load_f = tuple(Fraction(str(v)) for v in mix(c, r['workload']))
                if groups:
                    read_f, inp_f, out_f = (Fraction(groups[i]) for i in range(3))
                    write_f = Fraction(groups[3]) if groups[3] else Fraction(0)
                    real_price = float(r['real_usd_per_mtok'])
                else:
                    tiered = _tiered_weights(r, load_f)
                    if tiered is None:
                        parity_blocked.add(model)
                        continue
                    inp_f, read_f, write_f, out_f = tiered
                    # The published blend was verified above. Compare the base tier with itself.
                    real_price = float(dot(load_f, tiered))
            except (ValueError, KeyError, TypeError):
                parity_blocked.add(model)
                continue
            weights_f = (inp_f, read_f, write_f, out_f)
            if min(inp_f, out_f) > 0 and math.isclose(
                float(dot(load_f, weights_f)), real_price, rel_tol=1e-5, abs_tol=1e-8
            ):
                if groups and min(weights_f) > 0:
                    parity_prices[model].add(weights_f)
                else:
                    parity_blocked.add(model)
                rel = tuple(v / out_f for v in weights_f)
                weights = tuple(float(v) for v in weights_f)
                grade = r['confidence']
                if rel in by_ratio[model]:
                    prev_wf, prev_w, prev_grade = by_ratio[model][rel]
                    if (weights_f[3], weights_f) < (prev_wf[3], prev_wf):
                        canonical_f, canonical = weights_f, weights
                    else:
                        canonical_f, canonical = prev_wf, prev_w
                    grade = min((prev_grade, grade), key=LEVELS.index)
                    by_ratio[model][rel] = (canonical_f, canonical, grade)
                else:
                    by_ratio[model][rel] = (weights_f, weights, grade)
            else:
                parity_blocked.add(model)
    rates = defaultdict(
        set,
        {
            model: {(w, g) for _, w, g in entries.values()}
            for model, entries in by_ratio.items()
        },
    )
    supplement(root, c, plans, metered_models, rates)
    _derive_claude_parity_plans(c, plans, parity_prices, parity_blocked)
    has_supplement = any('_rate' in p for items in plans.values() for p in items)
    require(plans and (rates or (not metered_models and has_supplement)),
            'upstream schema or price format changed')
    return c, plans, rates


def confidence(batch, costs):
    n, people = len(batch), named_authors(batch)
    level = 3 if n >= 10 and people >= 3 else 2 if n >= 5 and people >= 2 else int(n >= 1)
    if n >= 3:
        a, _, b = quantiles(costs, n=4, method='inclusive')
        if b - a > median(costs) * Fraction(1, 2):
            level = max(1, level - 1)
    return level


def estimate(batch, plan, c, rates):
    require(
        plan['workload'] + 'TokenMix' in c
        and not plan['unmetered']
        and not plan['promo_until'],
        'unsupported quota or promotion',
    )
    require(len(rates) == 1, 'missing or ambiguous weights')
    (w, grade), = rates
    require(plan['confidence'] in LEVELS[1:] and grade in LEVELS[1:], 'invalid confidence')
    quota, fee = float(plan['monthly_tokens']), float(plan['price_usd'])
    require(0 < quota < math.inf and 0 < fee < math.inf, 'invalid quota or fee')
    load = mix(c, plan['workload'])
    require(not load[2] or w[2], 'no write rate')
    w_f = tuple(Fraction(str(v)) for v in w)
    load_f = tuple(Fraction(str(v)) for v in load)
    quota_f = Fraction(str(plan['monthly_tokens']).strip())
    fee_f = Fraction(str(plan['price_usd']).strip())
    usable = batch if w_f[2] else [s for s in batch if not s['usage']['cache_write']]
    if not w_f[2] and batch and not usable:
        raise _SkipError('unpriced cache writes', n=0, authors=0)
    costs = [dot([s['usage'][k] for k in FIELDS], w_f) for s in usable]
    level = min(confidence(usable, costs), LEVELS.index(plan['confidence']), LEVELS.index(grade))
    result = dict(
        n=len(usable),
        authors=named_authors(usable),
        samples=[s['sample'] for s in usable],
        confidence=LEVELS[level],
        ranked=level >= 1,
        usd=fee,
        monthly_tokens=quota,
        workload=plan['workload'],
        standard_mix=load,
        weights=w,
        data_date=plan['data_date'],
    )
    anonymous_n = sum(s['author'] == ANON_AUTHOR for s in usable)
    if anonymous_n:
        result['anonymous_samples'] = anonymous_n
    if level >= 1:
        ppm_f = quota_f * dot(load_f, w_f) / median(costs)
        # Preserve exact rates for multi-subscription and time projections.
        speed = Fraction(3600000) / median([Fraction(s['duration_ms']) for s in usable])
        result.update(
            ppm_ratio=[str(ppm_f.numerator), str(ppm_f.denominator)],
            speed_ratio=[str(speed.numerator), str(speed.denominator)],
            ppm=math.floor(ppm_f),
            per_usd=round(float(ppm_f / fee_f), 3),
            pph=round(3600000 / median(s['duration_ms'] for s in usable), 3),
        )
    return result


# Exact submission harness IDs -> upstream subscription IDs. A model match
# alone cannot establish that a client belongs to a particular subscription.
_GOOGLE = {'google_ai_pro_us', 'google_ai_ultra_5x_us', 'google_ai_ultra_20x_us'}
_CLAUDE = {'claude_pro', 'claude_max_5x', 'claude_max_20x', 'claude_team'}
_M_PLAN = {
    f'minimax_m_plan_{tier}_{region}{cycle}{period}'
    for tier in ('go', 'explore', 'build', 'scale')
    for region in ('cn', 'global')
    for cycle in ('', '_annual')
    for period in ('', '_peak', '_offpeak', '_day', '_night')
}
CLIENT_PLANS = {
    'mcode': _M_PLAN,
    'agy-cli': _GOOGLE,
    'gemini-cli': _GOOGLE,
    'devin-cli': {'devin_pro', 'devin_max'},
    'factory-droid': {'droid_pro', 'droid_max'},
    'codex-cli': {'chatgpt_plus', 'chatgpt_pro_10x', 'chatgpt_pro_20x'},
    'claude-code': _CLAUDE,
    'claude-app': _CLAUDE,
    'kimi-code': {
        'kimi_allegretto_cn',
        'kimi_moderato_cn',
        'kimi_allegro_cn',
        'kimi_andante_cn',
        'kimi_plus_cn',
        'kimi_pro_cn',
        'kimi_max_cn',
        'kimi_ultra_cn',
    },
    'cursor-cli': {
        'cursor_pro',
        'cursor_pro_plus',
        'cursor_ultra',
        'cursor_ultra_fast',
        'cursor_pro_composer_fast',
        'cursor_pro_plus_composer_fast',
        'cursor_ultra_composer_fast',
    },
    'grok-build': {'supergrok', 'supergrok_lite', 'supergrok_plus', 'supergrok_heavy'},
    'opencode': {'opencode_go'},
}


def report(entries, root):
    c, plans, rates = upstream(root)
    groups = defaultdict(list)
    result = dict(
        conventions=c['updatedAt'],
        ranked=[],
        projections=[],
        estimates=[],
        gallery=[],
        archive=[],
        skipped=[],
        works=[],
    )
    for s in entries:
        result['works'].append(s)
        if not passed_gates(s):
            result['archive'].append(s['sample'])
            continue
        result['gallery'].append(s['sample'])
        if s['model'] in UNIDENTIFIED_MODELS:
            continue
        usage = s.get('usage') or {}
        if (
            s.get('qualified')
            and s.get('setup') == 'clean'
            and s.get('duration_ms') is not None
            and None not in usage.values()
            and sum(usage.get(k) or 0 for k in FIELDS[:3]) > 0
        ):
            groups[tuple(s[k] for k in GROUP)].append(s)
    for key, batch in groups.items():
        model = key[0]
        model_plans = plans.get(model) or []
        if not model_plans:
            result['skipped'].append(dict(group=key, reason='no subscription'))
        for plan in model_plans:
            same_client = plan['plan_id'] in CLIENT_PLANS.get(key[1], ())
            row = dict(
                group=key,
                plan=plan['plan_id'],
                plan_name=(plan.get('plan_name') or '').strip() or plan['plan_id'],
                n=len(batch),
                authors=named_authors(batch),
            )
            try:
                selected = rates.get(model, set())
                source, evidence = 'metered', 'data/adopted.csv'
                if '_rate' in plan:
                    weights, source, evidence = plan['_rate']
                    selected = {(weights, 'low')}
                if '_rate_error' in plan:
                    raise ValueError(plan['_rate_error'])
                row.update(estimate(batch, plan, c, selected))
                row.update(weight_source=source, weight_evidence=evidence)
                if '_quota_derived' in plan:
                    row['quota_note'] = plan['_quota_derived']
            except (ValueError, KeyError) as e:
                extra = getattr(e, 'meta', {})
                result['skipped'].append(dict(row, **extra, reason=str(e), client_matched=same_client))
                continue
            if row['ranked'] and not same_client:
                result['projections'].append(dict(row, ranked=False, cross_client=True))
            elif row['ranked']:
                result['ranked'].append(row)
            elif 'ppm' in row:
                result['estimates'].append(row)
            else:
                result['skipped'].append(dict(row, reason='confidence demoted below low (high variance)'))
    result['ranked'].sort(key=lambda r: -r['ppm'])
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description='Validate submissions and build PPM v1 report.')
    parser.add_argument('upstream_dir', nargs='?', help='Path to real-api-pricing checkout for JSON report')
    parser.add_argument(
        '--require-browser',
        action='store_true',
        default=(os.environ.get('PPM_REQUIRE_BROWSER') == '1'),
        help='Fail if any submission could not complete Chromium browser verification',
    )
    parser.add_argument('--preview-dir', type=Path, help='Optional directory to render CI 6-frame strip previews')
    env_cache = os.environ.get('PPM_EVAL_CACHE_DIR', '').strip()
    parser.add_argument(
        '--cache-dir',
        type=Path,
        default=(Path(env_cache) if env_cache else None),
        help='Optional content-addressed browser evaluation cache directory (or env PPM_EVAL_CACHE_DIR)',
    )
    args = parser.parse_args(argv)

    entries = list(samples(Path('submissions'), preview_dir=args.preview_dir, cache_dir=args.cache_dir))
    unverified = [
        s['sample']
        for s in entries
        if s.get('evaluation_status') in ('preflight_only', 'infra_error')
    ]
    if unverified:
        msg = (
            '浏览器运动验收未完成（缺少匹配的 Playwright/Chromium 或发生渲染异常）：'
            + ', '.join(unverified)
        )
        if args.require_browser:
            print(msg, file=sys.stderr)
            raise SystemExit(2)
        print('警告：' + msg, file=sys.stderr)

    if args.upstream_dir:
        print(
            json.dumps(
                report(entries, Path(args.upstream_dir)),
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )
        )
    else:
        gallery_count = 0
        archive_count = 0
        for s in entries:
            checks = s['checks']
            passed = sum(v is None for v in checks.values())
            if passed_gates(s):
                gallery_count += 1
                tier = '达标可入榜' if s['qualified'] else '默认图鉴'
            else:
                archive_count += 1
                tier = '实验归档'
            print(
                s['sample'],
                f'{passed}/{len(checks)}',
                f"[{s.get('evaluation_status', 'unknown')} · {tier}]",
                ' / '.join(s['reasons']) or 'eligible for aggregation',
            )
        print(f'{len(entries)} submissions ({gallery_count} gallery, {archive_count} archive)')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    main()
