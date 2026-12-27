"""PPM v1. Python 3.11+, standard library only."""
import csv
import datetime as dt
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from acceptance import evaluate, SVG
from statistics import median, quantiles

FIELDS = ('input', 'cache_read', 'cache_write', 'output')
LEVELS = ('gallery', 'low', 'medium', 'high')
GROUP = ('model', 'harness', 'effort')


def require(ok, message):
    if not ok:
        raise ValueError(message)


class _SkipError(ValueError):
    def __init__(self, message, **meta):
        super().__init__(message)
        self.meta = meta


def check_html(raw):
    require(0 < len(raw) <= 512000, 'HTML size')
    s = re.sub(r'^\s*<!doctype html>', '', raw.decode('utf-8-sig'), flags=re.I)
    require('<!' not in re.sub(r'<!--.*?-->', '', s, flags=re.S)
            and '<?' not in s, 'declaration')
    root = ET.fromstring(s)
    allowed = set('html head meta title body svg g defs path rect ellipse circle polygon polyline line desc linearGradient radialGradient stop clipPath mask animateTransform'.split())
    attrs = set(('id lang charset style viewBox width height x y x1 y1 x2 y2 cx cy r rx ry d points '
                 'fill stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray stroke-dashoffset '
                 'stroke-miterlimit fill-rule opacity fill-opacity stroke-opacity transform '
                 'attributeName type dur repeatCount values offset stop-color stop-opacity gradientUnits '
                 'gradientTransform fx fy clip-path mask clip-rule vector-effect preserveAspectRatio '
                 'aria-label role').split())
    require(len(list(root.iter()))<=3000, 'too many elements')
    svg = root.find('body/'+SVG+'svg')
    require(svg is not None and root.tag=='html' and len(root.findall('body'))==1
            and len(root.find('body'))==1, 'use body > svg with SVG namespace')
    stack = [(root,0)]
    while stack:
        element,depth = stack.pop()
        require(depth<=40, 'nesting limit')
        stack.extend((child,depth+1) for child in element)
    for n in svg.iter():
        require(n.tag.startswith(SVG) and n.tag[len(SVG):] not in ('body','html','head','meta'), 'SVG namespace')
    for n in root.iter():
        if n.tag in ('html','head','meta','title','body'):
            require(set(n.attrib)<= {'lang','charset','style'}, 'HTML attributes')
        else:
            require(n.tag.startswith(SVG), 'unexpected namespace')
        if n.tag==SVG+'animateTransform':
            require(not len(n) and n.get('attributeName')=='transform'
                    and n.get('type') in ('translate','rotate','scale')
                    and set(n.attrib)=={'attributeName','type','values','dur','repeatCount'}
                    and re.fullmatch(r'[-0-9.,; +\n\r\t]+',n.get('values',''))
                    and re.fullmatch(r'[0-9.]+m?s',n.get('dur',''))
                    and n.get('repeatCount')=='indefinite', 'only numeric SMIL transform tracks')
    tags = []
    for node in root.iter():
        tag = node.tag.removeprefix('{http://www.w3.org/2000/svg}')
        tags.append(tag)
        require(tag in allowed, tag)
        for key, val in node.attrib.items():
            require(key in attrs and re.fullmatch('[a-zA-Z][-a-zA-Z0-9]*', key)
                    and not key.lower().startswith('on')
                    and key.lower() not in ('href','src','http-equiv','background','srcdoc'), key)
            clean = re.sub(r'url\(#[\w-]+\)', '', val)
            require(not re.search(r'url|@|:/{2}|\\|/\*|javascript:|data:', clean, re.I), key)
            if key.lower() == 'style':
                require(tag == 'body' and re.fullmatch(r'\s*margin\s*:\s*0(px)?\s*;?\s*', val), 'style')
        if tag == 'svg':
            require(node.get('viewBox') == '0 0 1200 900' and
                    node.get('width') == '1200' and node.get('height') == '900', 'canvas')
    require(root.tag == 'html' and tags.count('svg') == tags.count('body') == 1
            and root.find('body') is not None and 'svg' in tags[tags.index('body'):]
            and set(tags) & {'path','rect','ellipse','circle','polygon','polyline','line'}, 'structure')
    return svg


def samples(folder):
    seen = set()
    for d in sorted(folder.iterdir()):
        if d.name == '.gitkeep' and not d.is_symlink():
            continue
        require(not d.is_symlink() and d.is_dir() and re.fullmatch('[a-z0-9-]{1,39}_[0-9]{8}T[0-9]{6}Z', d.name), d)
        require({p.name for p in d.iterdir()} == {'pelican.html','metadata.json'}
                and all(p.is_file() and not p.is_symlink() for p in d.iterdir()), d)
        author, stamp = d.name.split('_')
        dt.datetime.strptime(stamp, '%Y%m%dT%H%M%SZ')
        raw = (d/'pelican.html').read_bytes()
        svg = check_html(raw)
        digest = hashlib.sha256(raw.strip()).hexdigest()
        require(digest not in seen, 'duplicate HTML')
        seen.add(digest)
        path = d/'metadata.json'
        require(path.stat().st_size <= 4096, d)
        m = json.loads(path.read_text(encoding='utf8'))
        require(isinstance(m, dict) and set(m) == {*GROUP, 'version', 'setup', 'duration_ms', 'usage', 'spec'} and m['spec'] == 'v1', d)
        for k in (*GROUP,'version'):
            require(isinstance(m[k],str) and re.fullmatch('[a-z0-9][a-z0-9.+_-]{0,95}',m[k]), k)
        require(m['setup'] in ('clean', 'custom'), 'setup')
        require(m['duration_ms'] is None or type(m['duration_ms']) is int and 0 < m['duration_ms'] < 10**12, d)
        u = m['usage']
        require(isinstance(u, dict) and set(u)==set(FIELDS) and all(x is None or type(x) is int and 0 <= x < 10**12
                                            for x in u.values()) and u['output'] != 0, d)
        checks = evaluate(svg)
        reasons = []
        if any(checks.values()):
            reasons.append('验收未全过')
        if None in u.values() or m['duration_ms'] is None or not sum(u[k] or 0 for k in FIELDS[:3]):
            reasons.append('计量不完整')
        if m['setup'] != 'clean':
            reasons.append('非纯净环境')
        yield dict(m, author=author, sample=d.name, checks=checks, reasons=reasons,
                   qualified=not reasons)


def mix(c, name):
    x = c[name+'TokenMix']
    a = (x.get('input',0), x['cache'], x.get('cacheWrite',0), x['output'])
    require(math.isclose(sum(a),1) and min(a)>=0, name)
    return a


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def upstream(root):
    data = root/'data'
    c = json.loads((data/'conventions.json').read_text(encoding='utf8'))
    with (data/'adopted.csv').open(encoding='utf-8-sig',newline='') as f:
        rows = list(csv.DictReader(f))
    by_ratio = defaultdict(dict)
    plans = defaultdict(list)
    for r in rows:
        model = r['served_model']
        if r['billing']=='subscription':
            plans[model].append(r)
        elif r['billing']=='metered':
            note = r['decision_note']
            match = (re.match(r'标价 cached ([\d.]+)/in ([\d.]+)/out ([\d.]+)(?:、缓存写\(5m\) \$([\d.]+))? ×', note)
                     or re.search(r'官方美元标价 cached/input/output=\$([\d.]+)/\$([\d.]+)/\$([\d.]+)(?:、缓存写\(5m\) \$([\d.]+))?', note))
            if not match or r['workload']+'TokenMix' not in c or r['confidence'] not in LEVELS[1:]:
                continue
            groups = match.groups()
            if '缓存写' in note and not groups[3]:
                continue
            try:
                read_f, inp_f, out_f = (Fraction(groups[i]) for i in range(3))
                write_f = Fraction(groups[3]) if groups[3] else Fraction(0)
                real_price = float(r['real_usd_per_mtok'])
                load_f = tuple(Fraction(str(v)) for v in mix(c, r['workload']))
            except (ValueError, KeyError, TypeError):
                continue
            weights_f = (inp_f, read_f, write_f, out_f)
            if min(inp_f, out_f) > 0 and math.isclose(float(dot(load_f, weights_f)),
                                                      real_price, rel_tol=1e-5, abs_tol=1e-8):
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
    rates = defaultdict(set, {model: {(w, g) for _, w, g in entries.values()}
                              for model, entries in by_ratio.items()})
    require(plans and rates,'upstream schema or price format changed')
    return c,plans,rates


def confidence(batch,costs):
    n,people = len(batch),len({s['author'] for s in batch})
    level = 3 if n>=10 and people>=3 else 2 if n>=5 and people>=2 else int(n>=1)
    if n>=3:
        a,_,b = quantiles(costs,n=4,method='inclusive')
        if b-a > median(costs)*Fraction(1,2):
            level = max(1, level - 1)
    return level


def estimate(batch,plan,c,rates):
    require(plan['workload']+'TokenMix' in c and not plan['unmetered']
            and not plan['promo_until'], 'unsupported quota or promotion')
    require(len(rates)==1,'missing or ambiguous weights')
    (w,grade), = rates
    require(plan['confidence'] in LEVELS[1:] and grade in LEVELS[1:], 'invalid confidence')
    quota,fee = float(plan['monthly_tokens']),float(plan['price_usd'])
    require(0 < quota < math.inf and 0 < fee < math.inf, 'invalid quota or fee')
    load = mix(c,plan['workload'])
    require(not load[2] or w[2], 'no write rate')
    w_f = tuple(Fraction(str(v)) for v in w)
    load_f = tuple(Fraction(str(v)) for v in load)
    quota_f = Fraction(str(plan['monthly_tokens']).strip())
    fee_f = Fraction(str(plan['price_usd']).strip())
    usable = batch if w_f[2] else [s for s in batch if not s['usage']['cache_write']]
    if not w_f[2] and batch and not usable:
        raise _SkipError('unpriced cache writes', n=0, authors=0)
    costs = [dot([s['usage'][k] for k in FIELDS],w_f) for s in usable]
    level = min(confidence(usable,costs),LEVELS.index(plan['confidence']),LEVELS.index(grade))
    result = dict(n=len(usable), authors=len({s['author'] for s in usable}),
                  samples=[s['sample'] for s in usable],
                  confidence=LEVELS[level], ranked=level>=1, usd=fee, monthly_tokens=quota,
                  workload=plan["workload"], standard_mix=load, weights=w, data_date=plan['data_date'])
    if level >= 1:
        ppm_f = quota_f*dot(load_f,w_f)/median(costs)
        # Preserve exact rates for multi-subscription and time projections.
        speed = Fraction(3600000) / median([Fraction(s['duration_ms']) for s in usable])
        result.update(ppm_ratio=[str(ppm_f.numerator), str(ppm_f.denominator)],
                      speed_ratio=[str(speed.numerator), str(speed.denominator)],
                      ppm=math.floor(ppm_f), per_usd=round(float(ppm_f/fee_f),3),
                      pph=round(3600000/median(s['duration_ms'] for s in usable),3))
    return result


# Exact submission harness IDs -> upstream subscription IDs. A model match
# alone cannot establish that a client belongs to a particular subscription.
_GOOGLE = {'google_ai_pro_us', 'google_ai_ultra_5x_us', 'google_ai_ultra_20x_us'}
_CLAUDE = {'claude_pro', 'claude_max_5x', 'claude_max_20x', 'claude_team'}
CLIENT_PLANS = {
    'agy-cli': _GOOGLE,
    'gemini-cli': _GOOGLE,
    'devin-cli': {'devin_pro', 'devin_max'},
    'factory-droid': {'droid_pro', 'droid_max'},
    'codex-cli': {'chatgpt_plus', 'chatgpt_pro_10x', 'chatgpt_pro_20x'},
    'claude-code': _CLAUDE,
    'claude-app': _CLAUDE,
    'kimi-code': {'kimi_allegretto_cn', 'kimi_moderato_cn', 'kimi_allegro_cn',
                  'kimi_andante_cn', 'kimi_plus_cn', 'kimi_pro_cn', 'kimi_max_cn',
                  'kimi_ultra_cn'},
    'cursor-cli': {'cursor_pro', 'cursor_pro_plus', 'cursor_ultra', 'cursor_ultra_fast',
                   'cursor_pro_composer_fast', 'cursor_pro_plus_composer_fast',
                   'cursor_ultra_composer_fast'},
    'grok-build': {'supergrok', 'supergrok_lite', 'supergrok_plus', 'supergrok_heavy'},
    'opencode': {'opencode_go'},
}


def report(entries,root):
    c,plans,rates = upstream(root)
    groups = defaultdict(list)
    result = dict(conventions=c['updatedAt'], ranked=[], projections=[], estimates=[], gallery=[], skipped=[])
    result['works'] = []
    for s in entries:
        result['works'].append(s)
        if not s.get('qualified') or s.get('setup') != 'clean' or None in s['usage'].values():
            result['gallery'].append(s['sample'])
        else:
            groups[tuple(s[k] for k in GROUP)].append(s)
    for key,batch in groups.items():
        model = key[0]
        model_plans = plans.get(model) or []
        if not model_plans:
            result['skipped'].append(dict(group=key,reason='no subscription'))
        for plan in model_plans:
            row = dict(group=key, plan=plan['plan_id'],
                       plan_name=(plan.get('plan_name') or '').strip() or plan['plan_id'],
                       n=len(batch), authors=len({s['author'] for s in batch}))
            try:
                row.update(estimate(batch,plan,c,rates.get(model, set())))
            except (ValueError,KeyError) as e:
                extra = getattr(e, 'meta', {})
                result['skipped'].append(dict(row, **extra, reason=str(e)))
                continue
            if row['ranked'] and row['plan'] not in CLIENT_PLANS.get(key[1], ()):
                result['projections'].append(dict(row, ranked=False, cross_client=True))
            elif row['ranked']:
                result['ranked'].append(row)
            elif 'ppm' in row:
                result['estimates'].append(row)
            else:
                result['skipped'].append(dict(row, reason='confidence demoted below low (high variance)'))
    result['ranked'].sort(key=lambda r:-r['ppm'])
    return result


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    entries = list(samples(Path('submissions')))
    if sys.argv[1:]:
        print(json.dumps(report(entries,Path(sys.argv[1])),indent=2,ensure_ascii=False,allow_nan=False))
    else:
        for s in entries:
            checks = s['checks']
            print(s['sample'], sum(v is None for v in checks.values()), '/', len(checks),
                  ' / '.join(s['reasons']) or 'eligible for aggregation')
        print(f'{len(entries)} gallery submissions')
