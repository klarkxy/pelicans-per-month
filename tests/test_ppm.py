import contextlib
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / 'scripts', ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from PIL import Image as PILImage

from build_site import _prepare_site_dir, ensure_previews, format_telemetry_value, render, telemetry_block
from ppm import (
    GATES,
    _tiered_weights,
    check_html,
    confidence,
    engine_fingerprint,
    estimate,
    eval_cache_key,
    main as ppm_main,
    passed_gates,
    report,
    samples,
    upstream,
)
from svg_v1 import sanitize_and_preflight

C = {'standardTokenMix': dict(input=.025, cache=.97, output=.005)}
P = dict(workload='standard', unmetered='', promo_until='', price_usd='20',
         monthly_tokens='1000000', confidence='high', data_date='2026-12-25')
R = {((2, .2, 0, 10), 'high')}

HTML = (
    b'<!doctype html><html><body style="margin:0">'
    b'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="900" viewBox="0 0 1200 900">'
    b'<g id="ground"><line x1="0" y1="800" x2="1200" y2="800" stroke="#333333" stroke-width="6"/></g>'
    b'<g id="wheel"><circle id="rim" cx="600" cy="680" r="120" fill="none" stroke="#222222" stroke-width="8"/>'
    b'<line x1="600" y1="560" x2="600" y2="800" stroke="#444444" stroke-width="4"/></g>'
    b'<circle id="pedal-left" cx="550" cy="680" r="12" fill="#333333"/>'
    b'<circle id="pedal-right" cx="650" cy="680" r="12" fill="#555555"/>'
    b'<g id="leg-left"><path d="M580 500 L560 600 L550 670" fill="none" stroke="#cc6622" stroke-width="10"/></g>'
    b'<ellipse id="foot-left" cx="550" cy="675" rx="16" ry="8" fill="#cc6622"/>'
    b'<g id="leg-right"><path d="M620 500 L640 600 L650 670" fill="none" stroke="#aa4411" stroke-width="10"/></g>'
    b'<ellipse id="foot-right" cx="650" cy="675" rx="16" ry="8" fill="#aa4411"/>'
    b'<g id="body"><ellipse cx="600" cy="430" rx="85" ry="70" fill="#f5f0e1" stroke="#222222" stroke-width="4"/></g>'
    b'<path id="bill" d="M660 390 L790 410 Q725 470 660 430 Z" fill="#f59e0b" stroke="#222222" stroke-width="3"/>'
    b'<path id="wing-left" d="M540 420 Q470 390 430 430" fill="none" stroke="#d9cbb0" stroke-width="16"/>'
    b'<path id="wing-right" d="M660 420 Q730 390 770 430" fill="none" stroke="#d9cbb0" stroke-width="16"/>'
    b'<circle id="ball-red" cx="450" cy="240" r="18" fill="#ef4444"/>'
    b'<circle id="ball-yellow" cx="600" cy="180" r="18" fill="#fbbf24"/>'
    b'<circle id="ball-blue" cx="750" cy="240" r="18" fill="#2563eb"/>'
    b'</svg></body></html>'
)

PASS_CHECKS = {g: None for g in GATES}
SAMPLE_PROFILE = {
    'wing_sweep_r': 1.42,
    'ball_airborne_ratio': 0.725,
    'max_simultaneous_airborne': 3,
    'mean_simultaneous_airborne': 1.85,
    'velocity_smoothness_r_per_s': 0.18,
    'post_catch_wing_response_r': 0.24,
    'wheel_radius_px': 120.0,
    'eval_ms': 4200,
}


def fake_eval(status='pass', failed=None, profile=None):
    checks = {g: None for g in GATES}
    if failed:
        checks.update(failed)
    elif status == 'preflight_only':
        for g in GATES[1:]:
            checks[g] = '未执行浏览器运动终审'
    elif status == 'infra_error':
        for g in GATES[1:]:
            checks[g] = '渲染基础设施异常'
    return {
        'status': status,
        'exit_code': {'pass': 0, 'fail': 1, 'preflight_only': 2, 'infra_error': 3}[status],
        'checks': checks,
        'profile': dict(SAMPLE_PROFILE) if profile is None else profile,
        'preflight': SimpleNamespace(ok=True, error=None, canonical_svg_bytes=b'<svg/>'),
        'previews': None,
        'error': None,
    }


def batch(n=5, k=2):
    return [
        dict(
            author=str(i % k),
            duration_ms=1000,
            model='test',
            harness='cli',
            effort='high',
            setup='clean',
            sample=f'user{i}_20261226T0917{i:02d}Z',
            usage=dict(input=100, cache_read=0, cache_write=0, output=100),
            checks=dict(PASS_CHECKS),
            profile=dict(SAMPLE_PROFILE),
            evaluation_status='pass',
            reasons=[],
        )
        for i in range(n)
    ]


class SubmissionDocsTests(unittest.TestCase):
    def test_documented_client_coverage(self):
        from ppm import CLIENT_PLANS

        spec = (ROOT / 'docs/SPEC.md').read_text(encoding='utf8')
        guide = (ROOT / 'skills/ppm-submit/SKILL.md').read_text(encoding='utf8')
        recipes = set(re.findall(r'\(references/[^)]+\) *\| *`([a-z0-9-]+)`', guide))
        self.assertTrue({'cursor-cli', 'grok-build'} <= recipes)

        def ids(label):
            row = next(line for line in spec.splitlines() if line.startswith('| ' + label))
            return set(re.findall(r'`([a-z0-9-]+)`', row))

        self.assertEqual(ids('已有套餐映射'), set(CLIENT_PLANS))
        self.assertEqual(ids('有配方，暂无套餐映射'), recipes - CLIENT_PLANS.keys())


class DummySession:
    enters = 0

    def __enter__(self):
        DummySession.enters += 1
        return self

    def __exit__(self, *args):
        return False


@patch.dict('ppm.CLIENT_PLANS', {'cli': {'p1', 'example', 'p_named', 'p_blank', 'p_space', 'p_missing'}})
class Tests(unittest.TestCase):
    def test_open_model_identifiers(self):
        from ppm import public_metadata
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'alice_20261226T110000Z'
            folder.mkdir()
            (folder / 'pelican.html').write_bytes(HTML)
            meta = dict(spec='v1', harness='cli', version='1', effort='high', setup='clean',
                        duration_ms=1000, usage=batch(1)[0]['usage'])
            path = folder / 'metadata.json'
            for raw, expected in [('gateway/org/Qwen3:32B/', 'qwen3:32b'),
                                  (r'C:\models\Local-Q4_K_M.gguf', 'local-q4_k_m.gguf'),
                                  ('Anonymous', 'anonymous'), (None, 'unknown'), ('', 'unknown')]:
                with self.subTest(raw=raw), patch('ppm.evaluate_bytes', return_value=fake_eval()):
                    data = dict(meta, model=raw)
                    path.write_text(json.dumps(data), encoding='utf8')
                    self.assertEqual(json.loads(public_metadata(data))['model'], expected)
                    row, = samples(tmp, browser=False)
                    self.assertEqual(row['model'], expected)
                    self.assertEqual(row['qualified'], expected not in ('unknown', 'anonymous'))
            path.write_text(json.dumps(meta), encoding='utf8')
            self.assertEqual(json.loads(public_metadata(meta))['model'], 'unknown')
            row, = samples(tmp, browser=False)
            self.assertEqual(row['model'], 'unknown')
            self.assertFalse(row['qualified'])
            for bad in [dict(model=42), dict(model='bad/<tag>'), dict(model='x' * 97),
                        dict(model='ok', harness='cli:bad')]:
                path.write_text(json.dumps({**meta, **bad}), encoding='utf8')
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    list(samples(tmp, browser=False))

    def test_unidentified_models_stay_in_gallery_only(self):
        rows = [dict(s, model=model, qualified=True) for model in ('anonymous', 'unknown') for s in batch(2)]
        for i, row in enumerate(rows):
            row['sample'] = f'work{i}'
        plans = {s['model']: [dict(P, plan_id='test')] for s in rows}
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {})):
            out = report(rows, None)
        self.assertEqual(out['gallery'], [s['sample'] for s in rows])
        for key in ('ranked', 'projections', 'estimates', 'skipped'):
            self.assertEqual(out[key], [])

    def test_client_scope(self):
        plans = {'test': [dict(P, plan_id=k) for k in (
            'google_ai_pro_us', 'google_ai_ultra_20x_us', 'devin_pro', 'devin_max', 'devin_max_extra')]}
        rows = [dict(batch(1)[0], sample=h, harness=h, qualified=True)
                for h in ('agy-cli', 'devin-cli', 'unknown')]
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out = report(rows, None)
        self.assertEqual({(r['group'][1], r['plan']) for r in out['ranked']}, {
            ('agy-cli', 'google_ai_pro_us'), ('agy-cli', 'google_ai_ultra_20x_us'),
            ('devin-cli', 'devin_pro'), ('devin-cli', 'devin_max')})
        self.assertEqual(len(out['projections']), 11)
        for r in out['projections']:
            self.assertFalse(r['ranked'])
            self.assertTrue(r['cross_client'])
            self.assertEqual(r['samples'], [r['group'][1]])
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            google = report(rows[:1], None)
        self.assertNotIn('devin_pro', render(google, [], 'main'))

    def test_math(self):
        b = batch()
        b[-1]['usage']['output'] = 99999
        r = estimate(b, P, C, R)
        self.assertEqual((r['ppm'], r['per_usd'], r['pph'], r['confidence'], r['n'], r['authors']),
                         (245, 12.25, 3600, 'medium', 5, 2))
        self.assertEqual(r['samples'], [x['sample'] for x in b])
        self.assertEqual(tuple(r['standard_mix']), (.025, .97, 0, .005))

    def test_scale_invariant_exact_ppm_and_iqr_boundary(self):
        plan = dict(P, monthly_tokens='10000')
        b_int = batch(5, 2)
        for s in b_int:
            s['usage'] = dict(input=8, cache_read=7, cache_write=0, output=1)
        r_small = estimate(b_int, plan, C, {((0.1, 0.01, 0, 0.7), 'high')})
        r_large = estimate(b_int, plan, C, {((1, 0.1, 0, 7), 'high')})
        self.assertEqual(r_small['ppm'], 100)
        self.assertEqual(r_large['ppm'], 100)
        self.assertEqual(r_small['per_usd'], r_large['per_usd'])

        b_iqr = batch(5, 2)
        for s, mult in zip(b_iqr, (3, 3, 4, 5, 5)):
            s['usage'] = dict(input=8 * mult, cache_read=7 * mult, cache_write=0, output=1 * mult)
        q_small = estimate(b_iqr, plan, C, {((0.1, 0.01, 0, 0.7), 'high')})
        q_large = estimate(b_iqr, plan, C, {((1, 0.1, 0, 7), 'high')})
        self.assertEqual(q_small['confidence'], 'medium')
        self.assertEqual(q_large['confidence'], 'medium')
        self.assertEqual(q_small['ppm'], 25)
        self.assertEqual(q_large['ppm'], 25)

    def test_levels(self):
        for n, k, t in [(0, 1, 0), (1, 1, 1), (2, 2, 1), (3, 1, 1), (4, 2, 1),
                        (5, 1, 1), (5, 2, 2), (10, 2, 2), (10, 3, 3)]:
            self.assertEqual(confidence(batch(n, k), [1] * n), t)
        self.assertEqual(confidence(batch(10, 3), [1, 1, 1, 1, 2, 2, 10, 10, 10, 10]), 2)
        self.assertEqual(confidence(batch(), [1, 1, 2, 3, 3]), 1)
        self.assertEqual(confidence(batch(), [1, 1, 2, 2, 2]), 2)
        self.assertEqual(confidence(batch(3, 1), [1, 1, 100]), 1)
        single = estimate(batch(1, 1), P, C, R)
        self.assertEqual((single['n'], single['authors'], single['confidence'], single['ranked']),
                         (1, 1, 'low', True))
        self.assertEqual((single['ppm'], single['per_usd'], single['pph']), (245, 12.25, 3600.0))
        low_up = estimate(batch(), dict(P, confidence='low'), C, R)
        self.assertEqual((low_up['confidence'], low_up['ranked']), ('low', True))

    def test_refuse_unknown(self):
        for key in [dict(workload='measured'), dict(unmetered='true'), dict(promo_until='2026-12-31')]:
            with self.assertRaises(ValueError):
                estimate(batch(), dict(P, **key), C, R)
        with self.assertRaises(ValueError):
            estimate(batch(), P, C, set())
        with self.assertRaises(ValueError):
            estimate(batch(), P, C, {((2, .2, 0, 10), 'high'), ((3, .2, 0, 10), 'high')})
        with self.assertRaisesRegex(ValueError, 'invalid confidence'):
            estimate(batch(), dict(P, confidence='gallery'), C, R)
        with self.assertRaisesRegex(ValueError, 'invalid confidence'):
            estimate(batch(), P, C, {((2, .2, 0, 10), 'gallery')})
        rows = [dict(s, qualified=True) for s in batch(5, 2)]
        plans = {'test': [dict(P, plan_id='p_gal', confidence='gallery')]}
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out = report(rows, None)
        self.assertEqual(out['skipped'][0]['reason'], 'invalid confidence')

    def test_html(self):
        check_html(HTML)
        for bad in [b'<script/>', b'<image/>', b'<g onclick="x"/>', b'<path fill="url(https://example.org)"/>']:
            with self.assertRaises(ValueError):
                check_html(HTML.replace(b'</svg>', bad + b'</svg>'))

    def test_submission_and_shared_browser_session(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = dict(
                model='test',
                harness='cli',
                effort='high',
                version='1',
                setup='clean',
                duration_ms=1000,
                usage=dict(input=100, cache_read=0, cache_write=0, output=100),
                spec='v1',
            )
            for idx, (name, suffix) in enumerate([
                ('alice_20261226T091701Z', b'cx="450"'),
                ('bob_20261226T091702Z', b'cx="451"'),
                ('carol_20261226T091703Z', b'cx="452"'),
            ]):
                d = root / name
                d.mkdir()
                (d / 'pelican.html').write_bytes(HTML.replace(b'cx="450"', suffix))
                cur = dict(meta, setup='custom' if idx == 1 else 'clean')
                (d / 'metadata.json').write_text(json.dumps(cur), encoding='utf8')

            DummySession.enters = 0
            eval_results = [
                fake_eval('pass'),
                fake_eval('pass'),
                fake_eval('fail', failed={'pedaling': '双脚未跟随脚踏'}),
            ]
            with (
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', side_effect=eval_results) as mock_eval,
            ):
                rows = list(samples(root))

            # One shared BrowserSession across all 3 submissions
            self.assertEqual(DummySession.enters, 1)
            self.assertEqual(mock_eval.call_count, 3)
            self.assertTrue(all(call.kwargs['session'] is not None for call in mock_eval.call_args_list))

            by_sample = {r['sample']: r for r in rows}
            alice = by_sample['alice_20261226T091701Z']
            bob = by_sample['bob_20261226T091702Z']
            carol = by_sample['carol_20261226T091703Z']

            self.assertEqual(len(alice['checks']), 9)
            self.assertEqual(alice['evaluation_status'], 'pass')
            self.assertTrue(alice['qualified'])
            self.assertTrue(passed_gates(alice))
            self.assertEqual(alice['profile']['wing_sweep_r'], 1.42)

            self.assertEqual(bob['setup'], 'custom')
            self.assertEqual(bob['evaluation_status'], 'pass')
            self.assertFalse(bob['qualified'])
            self.assertTrue(passed_gates(bob))
            self.assertIn('非纯净环境', bob['reasons'])

            self.assertEqual(carol['evaluation_status'], 'fail')
            self.assertFalse(carol['qualified'])
            self.assertFalse(passed_gates(carol))
            self.assertIn('验收未全过', carol['reasons'])

            # Invalid setup, spec='v2', negative usage are rejected before launching browser
            bad_dir = root / 'alice_20261226T091701Z'
            for bad_setup in ('dirty', '', 'CLEAN', None, 123, True):
                with self.subTest(bad_setup=bad_setup):
                    (bad_dir / 'metadata.json').write_text(json.dumps(dict(meta, setup=bad_setup)), encoding='utf8')
                    with self.assertRaisesRegex(ValueError, 'setup'):
                        list(samples(root))
            (bad_dir / 'metadata.json').write_text(json.dumps(dict(meta, spec='v2')), encoding='utf8')
            with self.assertRaises(ValueError):
                list(samples(root))
            bad_usage = dict(meta, usage=dict(meta['usage'], input=-1))
            (bad_dir / 'metadata.json').write_text(json.dumps(bad_usage), encoding='utf8')
            with self.assertRaises(ValueError):
                list(samples(root))

    def test_three_tier_separation_in_report(self):
        clean_pass = dict(batch(1)[0], author='alice', sample='alice_20261226T091701Z', qualified=True)
        custom_pass = dict(
            batch(1)[0],
            author='bob',
            sample='bob_20261226T091702Z',
            setup='custom',
            qualified=False,
            reasons=['非纯净环境'],
        )
        missing_usage_pass = dict(
            batch(1)[0],
            author='carol',
            sample='carol_20261226T091703Z',
            usage=dict(input=100, cache_read=0, cache_write=0, output=None),
            qualified=False,
            reasons=['计量不完整'],
        )
        unpriced_pass = dict(
            batch(1)[0],
            author='dave',
            sample='dave_20261226T091704Z',
            model='unpriced-model',
            qualified=True,
        )
        failed_motion = dict(
            batch(1)[0],
            author='erin',
            sample='erin_20261226T091705Z',
            evaluation_status='fail',
            checks={**PASS_CHECKS, 'juggling': '缺少多球同时腾空窗口'},
            qualified=False,
            reasons=['验收未全过'],
        )
        preflight_only = dict(
            batch(1)[0],
            author='frank',
            sample='frank_20261226T091706Z',
            evaluation_status='preflight_only',
            checks={g: (None if g == 'structure' else '未执行浏览器终审') for g in GATES},
            qualified=False,
            reasons=['未完成浏览器终审'],
        )
        entries = [clean_pass, custom_pass, missing_usage_pass, unpriced_pass, failed_motion, preflight_only]
        plans = {'test': [dict(P, plan_id='p1', plan_name='Plan One')]}
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out = report(entries, None)

        # Tier 1: ranked only includes clean + 9/9 + complete usage + matching plan
        self.assertEqual(len(out['ranked']), 1)
        self.assertEqual(out['ranked'][0]['samples'], [clean_pass['sample']])
        self.assertEqual(out['ranked'][0]['n'], 1)
        self.assertEqual(out['ranked'][0]['confidence'], 'low')

        # Tier 2: gallery includes ALL 9/9 passing works (ranked + custom + missing usage + unpriced)
        self.assertEqual(
            set(out['gallery']),
            {clean_pass['sample'], custom_pass['sample'], missing_usage_pass['sample'], unpriced_pass['sample']},
        )

        # Tier 3: archive includes non-passing works, strictly excluded from gallery and rankings
        self.assertEqual(set(out['archive']), {failed_motion['sample'], preflight_only['sample']})
        self.assertEqual(set(out['gallery']) & set(out['archive']), set())
        self.assertEqual(set(out['gallery']) | set(out['archive']), {w['sample'] for w in out['works']})

    def test_require_browser_fails_on_preflight_only(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            sdir = root / 'submissions' / 'alice_20261226T091701Z'
            sdir.mkdir(parents=True)
            (sdir / 'pelican.html').write_bytes(HTML)
            meta = dict(
                model='test', harness='cli', effort='high', version='1', setup='clean',
                duration_ms=1000, usage=dict(input=100, cache_read=0, cache_write=0, output=100), spec='v1',
            )
            (sdir / 'metadata.json').write_text(json.dumps(meta), encoding='utf8')
            with (
                contextlib.chdir(root),
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', return_value=fake_eval('preflight_only')),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    ppm_main(['--require-browser'])
                self.assertEqual(ctx.exception.code, 2)

    def test_upstream_patterns_and_scale_invariant_dedup(self):
        conventions = {
            'updatedAt': '2026-12-25',
            'standardTokenMix': {'input': 0.025, 'cache': 0.97, 'output': 0.005},
            'anthropicTokenMix': {'cache': 0.97, 'cacheWrite': 0.025, 'output': 0.005},
            'brokenTokenMix': {'input': 0.5, 'cache': 0.9, 'output': 0.5},
        }
        csv_rows = [
            dict(plan_id='ds_plan', plan_name='DeepSeek Plan', billing='subscription', price_usd='20',
                 served_model='deepseek-v4-flash', monthly_tokens='1000000', real_usd_per_mtok='0.02',
                 unmetered='', promo_until='', confidence='high', decision_note='', workload='standard',
                 data_date='2026-12-25'),
            dict(plan_id='ds_peak', plan_name='Peak', billing='metered', price_usd='',
                 served_model='deepseek-v4-flash', monthly_tokens='', real_usd_per_mtok='0.03118',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.014/in 0.44/out 1.32 × 项目统一标准负载',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='ds_offpeak', plan_name='Offpeak', billing='metered', price_usd='',
                 served_model='deepseek-v4-flash', monthly_tokens='', real_usd_per_mtok='0.01559',
                 unmetered='', promo_until='', confidence='medium',
                 decision_note='标价 cached 0.007/in 0.22/out 0.66 × 项目统一标准负载',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='rat_a', plan_name='Rat A', billing='metered', price_usd='',
                 served_model='rational-model', monthly_tokens='', real_usd_per_mtok='0.05157',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.001/in 1/out 5.12 × 项目统一标准负载',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='rat_b', plan_name='Rat B', billing='metered', price_usd='',
                 served_model='rational-model', monthly_tokens='', real_usd_per_mtok='0.25785',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.005/in 5/out 25.6 × 项目统一标准负载',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='ds41_off', plan_name='4.1 Off', billing='metered', price_usd='',
                 served_model='deepseek-v4.1-flash', monthly_tokens='', real_usd_per_mtok='0.00966',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='旧0.00811；改用官方美元标价 cached/input/output=$0.003/$0.15/$0.60，套项目统一标准负载。',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='ds41_peak', plan_name='4.1 Peak', billing='metered', price_usd='',
                 served_model='deepseek-v4.1-flash', monthly_tokens='', real_usd_per_mtok='0.01932',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='旧0.01623；改用官方美元标价 cached/input/output=$0.006/$0.30/$1.20，套项目统一标准负载。',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='p2_cw', plan_name='P2 CW', billing='metered', price_usd='',
                 served_model='p2-cache-write', monthly_tokens='', real_usd_per_mtok='0.419',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='官方美元标价 cached/input/output=$0.2/$4.0/$20.0、缓存写(5m) $5',
                 workload='anthropic', data_date='2026-12-25'),
            dict(plan_id='unparsed_cw', plan_name='Unparsed CW', billing='metered', price_usd='',
                 served_model='unparsed-cw-model', monthly_tokens='', real_usd_per_mtok='0.00966',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='官方美元标价 cached/input/output=$0.003/$0.15/$0.60（另含缓存写费用）',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='broken_mix', plan_name='Broken Mix', billing='metered', price_usd='',
                 served_model='broken-mix-model', monthly_tokens='', real_usd_per_mtok='0.5',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.1/in 1.0/out 5.0 × 异常负载',
                 workload='broken', data_date='2026-12-25'),
            dict(plan_id='gal_conf', plan_name='Gallery Conf', billing='metered', price_usd='',
                 served_model='gallery-conf-model', monthly_tokens='', real_usd_per_mtok='0.294',
                 unmetered='', promo_until='', confidence='gallery',
                 decision_note='标价 cached 0.2/in 2.0/out 10.0 × 项目统一标准负载',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='claude_api', plan_name='Claude API', billing='metered', price_usd='',
                 served_model='claude-opus-5.5', monthly_tokens='', real_usd_per_mtok='0.419',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.2/in 4.0/out 20.0、缓存写(5m) $5 × Anthropic 统一负载',
                 workload='anthropic', data_date='2026-12-25'),
            dict(plan_id='bad_math', plan_name='Bad', billing='metered', price_usd='',
                 served_model='bad-model', monthly_tokens='', real_usd_per_mtok='0.999',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='官方美元标价 cached/input/output=$0.003/$0.15/$0.60，套项目统一标准负载。',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='amb_a', plan_name='Amb A', billing='metered', price_usd='',
                 served_model='ambiguous-model', monthly_tokens='', real_usd_per_mtok='0.294',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.2/in 2.0/out 10.0 × 项目统一标准负载',
                 workload='standard', data_date='2026-12-25'),
            dict(plan_id='amb_b', plan_name='Amb B', billing='metered', price_usd='',
                 served_model='ambiguous-model', monthly_tokens='', real_usd_per_mtok='0.344',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.2/in 4.0/out 10.0 × 项目统一标准负载',
                 workload='standard', data_date='2026-12-25'),
        ]
        with TemporaryDirectory() as tmp:
            data = Path(tmp) / 'data'
            data.mkdir()
            (data / 'conventions.json').write_text(json.dumps(conventions), encoding='utf8')
            with (data / 'adopted.csv').open('w', encoding='utf8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
                writer.writeheader()
                writer.writerows(csv_rows)
            _, plans, rates = upstream(Path(tmp))

        self.assertEqual(rates['deepseek-v4-flash'], {((0.22, 0.007, 0.0, 0.66), 'medium')})
        self.assertEqual(rates['rational-model'], {((1.0, 0.001, 0.0, 5.12), 'high')})
        self.assertEqual(rates['deepseek-v4.1-flash'], {((0.15, 0.003, 0.0, 0.6), 'high')})
        self.assertEqual(rates['p2-cache-write'], {((4.0, 0.2, 5.0, 20.0), 'high')})
        self.assertEqual(rates['unparsed-cw-model'], set())
        self.assertEqual(rates['broken-mix-model'], set())
        self.assertEqual(rates['gallery-conf-model'], set())
        self.assertEqual(rates['claude-opus-5.5'], {((4.0, 0.2, 5.0, 20.0), 'high')})
        self.assertEqual(rates['bad-model'], set())
        self.assertEqual(len(rates['ambiguous-model']), 2)
        with self.assertRaisesRegex(ValueError, 'missing or ambiguous weights'):
            estimate(batch(), P, conventions, rates['ambiguous-model'])

    def test_two_tier_list_price(self):
        load = (0, .97, .025, .005)
        row = dict(
            real_usd_per_mtok='0.021455',
            source='≤100K 档 cached $0.01/in $0.10/out $0.50、写 $0.125/5m；'
                   '>100K 档 5×（cached $0.05/in $0.50/out $2.50、写 $0.625/5m）；按 90/10 分段混合',
            decision_note='Anthropic 档混合价 $0.021455/MTok＝'
                          '≤100K 档 $0.015325（cached 0.01/写5m 0.125/out 0.5）×90%＋'
                          '>100K 档 $0.076625（cached 0.05/写5m 0.625/out 2.5）×10%；每档 × 统一负载',
        )
        load_f = tuple(Fraction(str(v)) for v in load)
        self.assertEqual(
            tuple(float(v) for v in _tiered_weights(row, load_f)), (.1, .01, .125, .5))

        def broken(key, old, new):
            self.assertEqual(row[key].count(old), 1, old)
            return dict(row, **{key: row[key].replace(old, new)})

        for name, bad in {
            'input not proportional': broken('source', 'in $0.50', 'in $0.40'),
            'source and note disagree': broken('source', '写 $0.625', '写 $0.600'),
            'shares do not sum to 100%': broken('decision_note', '×10%', '×20%'),
            'tier blend is wrong': broken('decision_note', '档 $0.015325', '档 $0.016325'),
            'total blend is wrong': dict(row, real_usd_per_mtok='0.0300'),
            'input price missing': broken('source', '/in $0.10', ''),
            'no source column': {k: v for k, v in row.items() if k != 'source'},
        }.items():
            with self.subTest(name):
                self.assertIsNone(_tiered_weights(bad, load_f))

        # End to end through upstream(): the model gets exactly one weight set.
        plan = dict(row, plan_id='haiku_api', billing='metered', served_model='claude-haiku-5.5',
                    confidence='high', workload='anthropic')
        sub = dict(P, plan_id='claude_pro', billing='subscription', served_model='claude-haiku-5.5',
                   workload='anthropic', source='', decision_note='', real_usd_per_mtok='')
        with TemporaryDirectory() as tmp:
            data = Path(tmp) / 'data'
            data.mkdir()
            (data / 'conventions.json').write_text(json.dumps(
                {'anthropicTokenMix': dict(zip(('input', 'cache', 'cacheWrite', 'output'), load))}))
            with (data / 'adopted.csv').open('w', encoding='utf8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=sorted(set(plan) | set(sub)))
                writer.writeheader()
                writer.writerows([plan, sub])
            _, _, rates = upstream(Path(tmp))
        self.assertEqual(rates['claude-haiku-5.5'], {((.1, .01, .125, .5), 'high')})

    def test_cache_write_filtering(self):
        b = batch(5, 2)
        b[0]['usage']['cache_write'] = 500
        b[0]['usage']['output'] = 999999
        b[0]['duration_ms'] = 999999
        r = estimate(b, P, C, R)
        self.assertEqual(r['n'], 4)
        self.assertEqual(r['authors'], 2)
        self.assertEqual(r['confidence'], 'low')
        self.assertTrue(r['ranked'])
        self.assertEqual(r['ppm'], 245)
        self.assertEqual(r['pph'], 3600.0)

        b_small = [dict(s, qualified=True) for s in batch(2, 2)]
        b_small[0]['usage']['cache_write'] = 1
        b_small[1]['usage']['cache_write'] = 1
        with self.assertRaisesRegex(ValueError, 'unpriced cache writes'):
            estimate(b_small, P, C, R)

        c_anth = {'anthropicTokenMix': dict(cache=.97, cacheWrite=.025, output=.005)}
        p_anth = dict(P, workload='anthropic')
        r_anth = {((4.0, 0.2, 5.0, 20.0), 'high')}
        b_anth = batch(5, 2)
        b_anth[0]['usage']['cache_write'] = 100
        res = estimate(b_anth, p_anth, c_anth, r_anth)
        self.assertEqual(res['n'], 5)
        self.assertTrue(res['ranked'])

    def test_plan_name_carried(self):
        rows = [dict(s, qualified=True) for s in batch(5, 2)]
        plans = {'test': [
            dict(P, plan_id='p_named', plan_name='  Named Tier  '),
            dict(P, plan_id='p_blank', plan_name=''),
            dict(P, plan_id='p_space', plan_name='   '),
            dict(P, plan_id='p_missing'),
        ]}
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out = report(rows, None)
        by_id = {r['plan']: r for r in out['ranked']}
        self.assertEqual(by_id['p_named']['plan_name'], 'Named Tier')
        self.assertEqual(by_id['p_blank']['plan_name'], 'p_blank')
        self.assertEqual(by_id['p_space']['plan_name'], 'p_space')
        self.assertEqual(by_id['p_missing']['plan_name'], 'p_missing')

    def test_build_site_canonical_svg_strip_previews_telemetry_and_archive_separation(self):
        self.assertEqual(format_telemetry_value(None, lambda v: f'{v:.2f} R'), '—')
        self.assertEqual(format_telemetry_value(float('nan'), lambda v: f'{v:.2f} R'), '—')
        self.assertEqual(format_telemetry_value(False, lambda v: f'{v:.2f} R'), '—')
        self.assertEqual(format_telemetry_value(1.5, lambda v: f'{v:.2f} R'), '1.50 R')

        tel_html = telemetry_block({**SAMPLE_PROFILE, 'post_catch_wing_response_r': None})
        self.assertIn('1.42 R', tel_html)
        self.assertIn('72.5%', tel_html)
        self.assertIn('3 球', tel_html)
        self.assertIn('0.18 R/s', tel_html)
        self.assertIn('<dt>接球翼端响应</dt><dd>—</dd>', tel_html)
        self.assertNotRegex(tel_html, r'\b(PASS|FAIL|SCORE|GRADE|BADGE)\b')

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'web').mkdir(exist_ok=True)
            shutil.copy(ROOT / 'web' / 'site.html', root / 'web' / 'site.html')
            pass_id = 'alice_20261226T091703Z'
            fail_id = 'bob_20261226T091704Z'
            raw_by_id = {}
            for sid, mod in ((pass_id, b'cx="450"'), (fail_id, b'cx="455"')):
                sdir = root / 'submissions' / sid
                sdir.mkdir(parents=True)
                raw = HTML.replace(b'cx="450"', mod).replace(b'<g id="ground">', b'<!-- raw contributor comment --><g id="ground">')
                (sdir / 'pelican.html').write_bytes(raw)
                raw_by_id[sid] = raw

            pass_entry = dict(
                batch(1)[0],
                author='alice',
                sample=pass_id,
                usage=dict(input=12345, cache_read=0, cache_write=None, output=67890),
                checks=dict(PASS_CHECKS),
                profile={**SAMPLE_PROFILE, 'post_catch_wing_response_r': None},
                evaluation_status='pass',
                reasons=['计量不完整'],
                qualified=False,
            )
            fail_entry = dict(
                batch(1)[0],
                author='bob',
                sample=fail_id,
                checks={**PASS_CHECKS, 'pedaling': '双脚未跟随脚踏'},
                profile={k: None for k in SAMPLE_PROFILE},
                evaluation_status='fail',
                reasons=['验收未全过'],
                qualified=False,
            )
            ranked_row = dict(
                group=['model', 'cli', 'high'],
                plan='plan_id_1',
                plan_name='Pro <Plus> @ENTRIES@',
                samples=[pass_id],
                ppm=1234, usd=20, per_usd=61.7, pph=40.5, n=5, authors=2, confidence='medium',
            )
            rep = dict(ranked=[ranked_row], estimates=[], skipped=[], gallery=[pass_id], archive=[fail_id])

            def fake_render_previews(canonical_svg_bytes, out_dir, sample_id, *, session=None):
                out_dir = Path(out_dir)
                strip = out_dir / f'{sample_id}_strip.png'
                strip.write_bytes(b'\x89PNG\r\n\x1a\n')
                return {'strip': strip}

            DummySession.enters = 0
            with (
                contextlib.chdir(root),
                patch('build_site.BrowserSession', DummySession),
                patch('build_site.render_previews', side_effect=fake_render_previews),
            ):
                preview_dir = root / '_site' / 'previews'
                page = render(rep, [pass_entry, fail_entry], '@RANK@', preview_dir=preview_dir)
                with self.assertRaises(ValueError):
                    ensure_previews('../escape', root / 'submissions' / pass_id / 'pelican.html', preview_dir)

            # One shared BrowserSession; Layer-A canonical .svg + CI _strip.png created (zero .webp / zero raw HTML!)
            self.assertEqual(DummySession.enters, 1)
            for sid in (pass_id, fail_id):
                svg_p = preview_dir / f'{sid}.svg'
                strip_p = preview_dir / f'{sid}_strip.png'
                self.assertTrue(svg_p.is_file())
                self.assertTrue(strip_p.is_file())
                expected_canonical = sanitize_and_preflight(raw_by_id[sid]).canonical_svg_bytes
                emitted_svg = svg_p.read_bytes()
                self.assertEqual(emitted_svg, expected_canonical)
                self.assertTrue(emitted_svg.startswith(b'<svg xmlns="http://www.w3.org/2000/svg"'))
                self.assertNotIn(b'raw contributor comment', emitted_svg)
                self.assertNotIn(b'<html', emitted_svg)
                self.assertNotIn(b'<script', emitted_svg)
            self.assertEqual(list(preview_dir.glob('*.webp')), [])
            self.assertEqual(list(preview_dir.glob('*.html')), [])
            self.assertNotIn('.webp', page)
            self.assertNotIn('data:image/svg+xml', page)
            self.assertIn(f'src="previews/{pass_id}.svg"', page)
            self.assertIn(f'src="previews/{pass_id}_strip.png"', page)
            self.assertIn("img-src 'self'", page)
            self.assertIn('Pro &lt;Plus&gt; @ENTRIES@', page)
            self.assertIn('tree/@RANK@', page)
            self.assertIn('输入 12,345 · 缓存读 0 · 缓存写 — · 输出 67,890', page)

            # Default gallery contains pass_id and NOT fail_id; archive contains fail_id
            gallery_idx = page.index('<h2>默认图鉴（达标作品）</h2>')
            archive_idx = page.index('实验记录（未达标归档 · 1 幅）')
            gallery_section = page[gallery_idx:archive_idx]
            archive_section = page[archive_idx:]
            self.assertIn(pass_id, gallery_section)
            self.assertNotIn(fail_id, gallery_section)
            self.assertIn(fail_id, archive_section)
            self.assertIn('双脚未跟随脚踏', archive_section)
            self.assertIn('<div><b>1</b>达标作品</div>', page)

    def test_eval_cache_hit_miss_invalidation_safety_and_single_browser_pipeline(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'web').mkdir(exist_ok=True)
            shutil.copy(ROOT / 'web' / 'site.html', root / 'web' / 'site.html')
            subs = root / 'submissions'
            cache_dir = root / 'cache'
            meta = dict(
                model='test', harness='cli', effort='high', version='1', setup='clean',
                duration_ms=1000, usage=dict(input=100, cache_read=0, cache_write=0, output=100), spec='v1',
            )
            s1_id = 'alice_20261226T091701Z'
            s2_id = 'bob_20261226T091702Z'
            raw1 = HTML.replace(b'cx="450"', b'cx="451"')
            raw2 = HTML.replace(b'cx="450"', b'cx="452"')
            for sid, raw in ((s1_id, raw1), (s2_id, raw2)):
                d = subs / sid
                d.mkdir(parents=True)
                (d / 'pelican.html').write_bytes(raw)
                (d / 'metadata.json').write_text(json.dumps(meta), encoding='utf8')

            def make_png_bytes(color):
                buf = io.BytesIO()
                PILImage.new('RGB', (4, 2), color).save(buf, format='PNG')
                return buf.getvalue()

            png_bytes = make_png_bytes((20, 120, 220))
            png_bytes_alt = make_png_bytes((220, 40, 40))
            png_sha = hashlib.sha256(png_bytes).hexdigest()

            def eval_with_strip(raw, *, preview_dir=None, sample_id=None, **kw):
                if preview_dir is not None and sample_id:
                    Path(preview_dir).mkdir(parents=True, exist_ok=True)
                    (Path(preview_dir) / f'{sample_id}_strip.png').write_bytes(png_bytes)
                if raw == raw2:
                    return fake_eval('fail', failed={'wings': '双翅未摆动'})
                return fake_eval('pass')

            # 1. Cold cache without preview_dir (like daily.sh): 1 BrowserSession, populates BOTH JSON and _strip.png
            DummySession.enters = 0
            with (
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
            ):
                rows_cold = list(samples(subs, cache_dir=cache_dir))
            self.assertEqual(DummySession.enters, 1)
            self.assertEqual(mock_eval.call_count, 2)
            self.assertEqual([r['evaluation_status'] for r in rows_cold], ['pass', 'fail'])
            # No leftover .tmp files (atomic os.replace)
            self.assertEqual(list(cache_dir.glob('*.tmp')), [])
            k1 = eval_cache_key(raw1)
            k2 = eval_cache_key(raw2)
            self.assertTrue((cache_dir / f'{k1}.json').is_file())
            self.assertTrue((cache_dir / f'{k1}_strip.png').is_file())
            self.assertTrue((cache_dir / f'{k2}.json').is_file())
            self.assertTrue((cache_dir / f'{k2}_strip.png').is_file())

            # 2. Warm cache WITH preview_dir (like ppm.py --preview-dir _site/previews): 0 BrowserSession, copies strips,
            #    and preserves exact GATES order!
            site_dir = root / '_site'
            preview_dir = site_dir / 'previews'
            DummySession.enters = 0
            with (
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
            ):
                rows_warm = list(samples(subs, preview_dir=preview_dir, cache_dir=cache_dir))
            self.assertEqual(DummySession.enters, 0)
            self.assertEqual(mock_eval.call_count, 0)
            self.assertEqual(rows_warm, rows_cold)
            for row in rows_warm:
                self.assertEqual(list(row['checks'].keys()), list(GATES))
            self.assertEqual((preview_dir / f'{s1_id}_strip.png').read_bytes(), png_bytes)
            self.assertEqual((preview_dir / f'{s2_id}_strip.png').read_bytes(), png_bytes)

            # 3. build_site.py _prepare_site_dir + render reuses verified strips with ZERO Chromium,
            # cleans manifest dotfiles, and writes fresh canonical .svg!
            self.assertTrue((preview_dir / '.ppm-strip-keys.json').is_file())
            (preview_dir / 'stale_20261225T000000Z_strip.png').write_bytes(png_bytes)
            (site_dir / 'old.html').write_text('stale', encoding='utf8')
            prepared_previews, verified_strips = _prepare_site_dir(site_dir, [s1_id, s2_id], submissions_dir=subs)
            self.assertFalse((site_dir / 'old.html').exists())
            self.assertFalse((prepared_previews / '.ppm-strip-keys.json').exists())
            self.assertFalse((prepared_previews / 'stale_20261225T000000Z_strip.png').exists())
            self.assertTrue((prepared_previews / f'{s1_id}_strip.png').is_file())
            self.assertEqual(
                verified_strips,
                {
                    s1_id: {'key': k1, 'strip_sha256': png_sha},
                    s2_id: {'key': k2, 'strip_sha256': png_sha},
                },
            )

            # 3a. _prepare_site_dir refuses symlink root without touching symlink target!
            target_dir = root / 'keep_me'
            target_dir.mkdir()
            sentinel = target_dir / 'notes.txt'
            sentinel.write_text('do-not-delete', encoding='utf8')
            sym_site = root / 'sym_site'
            try:
                sym_site.symlink_to(target_dir, target_is_directory=True)
            except OSError:
                pass
            else:
                with self.assertRaisesRegex(ValueError, 'symlink'):
                    _prepare_site_dir(sym_site, [s1_id], submissions_dir=subs)
                self.assertEqual(sentinel.read_text(encoding='utf8'), 'do-not-delete')

            rep = dict(ranked=[], estimates=[], skipped=[], gallery=[s1_id], archive=[s2_id])
            DummySession.enters = 0
            with (
                contextlib.chdir(root),
                patch('build_site.BrowserSession', DummySession),
                patch('build_site.render_previews', side_effect=AssertionError('must not launch Chromium')),
            ):
                render(rep, rows_warm, 'main', preview_dir=prepared_previews, strip_manifest=verified_strips)
            self.assertEqual(DummySession.enters, 0)
            for sid, raw in ((s1_id, raw1), (s2_id, raw2)):
                self.assertEqual(
                    (prepared_previews / f'{sid}.svg').read_bytes(),
                    sanitize_and_preflight(raw).canonical_svg_bytes,
                )

            # 3b. Fail-closed: missing, corrupt, or mismatched manifest forces render_previews regeneration
            for manifest_content in (
                None,
                '{corrupt',
                json.dumps({
                    s1_id: {'key': '0000000000000000_stale', 'strip_sha256': png_sha},
                    s2_id: {'key': k2, 'strip_sha256': png_sha},
                }),
            ):
                with self.subTest(manifest_content=manifest_content):
                    mpath = prepared_previews / '.ppm-strip-keys.json'
                    if manifest_content is None:
                        mpath.unlink(missing_ok=True)
                    else:
                        mpath.write_text(manifest_content, encoding='utf8')
                    DummySession.enters = 0
                    regen_calls = []

                    def fake_regen(svg_bytes, out_dir, sample_id, *, session=None):
                        regen_calls.append(sample_id)
                        (Path(out_dir) / f'{sample_id}_strip.png').write_bytes(png_bytes)
                        return {'strip': Path(out_dir) / f'{sample_id}_strip.png'}

                    with (
                        contextlib.chdir(root),
                        patch('build_site.BrowserSession', DummySession),
                        patch('build_site.render_previews', side_effect=fake_regen),
                    ):
                        render(rep, rows_warm, 'main', preview_dir=prepared_previews)
                    self.assertEqual(DummySession.enters, 1)
                    if manifest_content and s2_id in manifest_content:
                        self.assertEqual(regen_calls, [s1_id])
                    else:
                        self.assertEqual(set(regen_calls), {s1_id, s2_id})
            (prepared_previews / '.ppm-strip-keys.json').unlink(missing_ok=True)

            # 4. Empty, truncated 8-byte PNG header, OR swapped PNG bytes force regeneration even with valid manifest
            for bad_png in (b'', b'\x89PNG\r\n\x1a\n', png_bytes_alt):
                with self.subTest(bad_png_len=len(bad_png)):
                    (prepared_previews / f'{s1_id}_strip.png').write_bytes(bad_png)
                    DummySession.enters = 0
                    regen_calls = []

                    def fake_regen_one(svg_bytes, out_dir, sample_id, *, session=None):
                        regen_calls.append(sample_id)
                        (Path(out_dir) / f'{sample_id}_strip.png').write_bytes(png_bytes)
                        return {'strip': Path(out_dir) / f'{sample_id}_strip.png'}

                    with (
                        contextlib.chdir(root),
                        patch('build_site.BrowserSession', DummySession),
                        patch('build_site.render_previews', side_effect=fake_regen_one),
                    ):
                        render(rep, rows_warm, 'main', preview_dir=prepared_previews, strip_manifest=verified_strips)
                    self.assertEqual(DummySession.enters, 1)
                    self.assertEqual(regen_calls, [s1_id])

            # 4b. Truncated 8-byte PNG OR cache JSON missing strip_sha256 is rejected on preview_dir hit and recomputed
            (cache_dir / f'{k1}_strip.png').write_bytes(b'\x89PNG\r\n\x1a\n')
            DummySession.enters = 0
            with (
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
            ):
                list(samples(subs, preview_dir=preview_dir, cache_dir=cache_dir))
            self.assertEqual(DummySession.enters, 1)
            self.assertEqual(mock_eval.call_count, 1)
            self.assertEqual((cache_dir / f'{k1}_strip.png').read_bytes(), png_bytes)

            no_sha_record = json.loads((cache_dir / f'{k1}.json').read_text(encoding='utf8'))
            no_sha_record.pop('strip_sha256', None)
            (cache_dir / f'{k1}.json').write_text(json.dumps(no_sha_record), encoding='utf8')
            DummySession.enters = 0
            with (
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
            ):
                list(samples(subs, preview_dir=preview_dir, cache_dir=cache_dir))
            self.assertEqual(DummySession.enters, 1)
            self.assertEqual(mock_eval.call_count, 1)

            # 4c. preflight_only / infra_error must never stamp a pre-existing _strip.png into .ppm-strip-keys.json
            stale_prev = root / 'stale_prev'
            stale_prev.mkdir()
            (stale_prev / f'{s1_id}_strip.png').write_bytes(png_bytes)
            with (
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', return_value=fake_eval('preflight_only')),
            ):
                list(samples(subs, preview_dir=stale_prev, evaluate_samples={s1_id}))
            self.assertFalse((stale_prev / f'{s1_id}_strip.png').exists())
            self.assertFalse((stale_prev / '.ppm-strip-keys.json').exists())

            # 5. PPM_ALLOW_UNPINNED_BROWSER (1/true/yes) disables cache AND strip manifest registration
            for val in ('1', 'true', ' YES '):
                with self.subTest(unpinned_val=val):
                    unpinned_cache = root / f'unpinned_cache_{val.strip().lower()}'
                    unpinned_prev = root / f'unpinned_prev_{val.strip().lower()}'
                    with (
                        patch.dict('os.environ', {'PPM_ALLOW_UNPINNED_BROWSER': val}),
                        patch('ppm.BrowserSession', DummySession),
                        patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
                    ):
                        list(samples(subs, preview_dir=unpinned_prev, cache_dir=unpinned_cache))
                    self.assertEqual(mock_eval.call_count, 2)
                    self.assertFalse(unpinned_cache.exists() and any(unpinned_cache.iterdir()))
                    self.assertFalse((unpinned_prev / '.ppm-strip-keys.json').exists())

            # 6. Engine fingerprint change invalidates cache
            DummySession.enters = 0
            with (
                patch('ppm.engine_fingerprint', return_value='f' * 64),
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
            ):
                list(samples(subs, cache_dir=cache_dir))
            self.assertEqual(DummySession.enters, 1)
            self.assertEqual(mock_eval.call_count, 2)

            # 7. NEVER cache preflight_only or infra_error
            for bad_status in ('preflight_only', 'infra_error'):
                fresh_cache = root / f'cache_{bad_status}'
                with (
                    patch('ppm.BrowserSession', DummySession),
                    patch('ppm.evaluate_bytes', return_value=fake_eval(bad_status)),
                ):
                    list(samples(subs, cache_dir=fresh_cache))
                self.assertFalse(fresh_cache.exists() and any(fresh_cache.iterdir()))

            # 8. Corrupt cache JSON, tampered status, or missing profile keys silently ignored and recomputed
            for bad_json in (
                '{not-json',
                json.dumps({'version': 99, 'status': 'pass', 'checks': dict(PASS_CHECKS), 'profile': dict(SAMPLE_PROFILE)}),
                json.dumps({'version': 1, 'status': 'preflight_only', 'checks': dict(PASS_CHECKS), 'profile': dict(SAMPLE_PROFILE)}),
                json.dumps({'version': 1, 'status': 'pass', 'checks': {'structure': None}, 'profile': dict(SAMPLE_PROFILE)}),
                json.dumps({'version': 1, 'status': 'pass', 'checks': {**PASS_CHECKS, 'wings': 'fail'}, 'profile': dict(SAMPLE_PROFILE)}),
                json.dumps({'version': 1, 'status': 'fail', 'checks': {**PASS_CHECKS, 'wings': ''}, 'profile': dict(SAMPLE_PROFILE)}),
                json.dumps({'version': 1, 'status': 'pass', 'checks': dict(PASS_CHECKS), 'profile': {}}),
                json.dumps({'version': 1, 'status': 'pass', 'checks': dict(PASS_CHECKS), 'profile': {**SAMPLE_PROFILE, 'eval_ms': 1.5}}),
            ):
                with self.subTest(bad_json=bad_json):
                    (cache_dir / f'{k1}.json').write_text(bad_json, encoding='utf8')
                    DummySession.enters = 0
                    with (
                        patch('ppm.BrowserSession', DummySession),
                        patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
                    ):
                        list(samples(subs, cache_dir=cache_dir))
                    self.assertEqual(DummySession.enters, 1)
                    self.assertEqual(mock_eval.call_count, 1)

            # 8. CLI --cache-dir and PPM_EVAL_CACHE_DIR env var both hit the cache
            cli_cache = root / 'cli_cache'
            DummySession.enters = 0
            with (
                contextlib.chdir(root),
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                ppm_main(['--cache-dir', str(cli_cache)])
            self.assertEqual(DummySession.enters, 1)
            self.assertEqual(mock_eval.call_count, 2)

            DummySession.enters = 0
            with (
                contextlib.chdir(root),
                patch.dict('os.environ', {'PPM_EVAL_CACHE_DIR': str(cli_cache)}),
                patch('ppm.BrowserSession', DummySession),
                patch('ppm.evaluate_bytes', side_effect=eval_with_strip) as mock_eval,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                ppm_main([])
            self.assertEqual(DummySession.enters, 0)
            self.assertEqual(mock_eval.call_count, 0)

            # 9. engine_fingerprint is deterministic and sensitive to file content (both flat and scripts/ repo layouts)
            fp_dir = root / 'engine_copy'
            fp_dir.mkdir()
            for rel in ('svg_v1.py', 'render_probe.py', 'acceptance.py', 'requirements.txt'):
                (fp_dir / rel).write_bytes(b'v1-' + rel.encode())
            fp_a = engine_fingerprint(fp_dir)
            self.assertEqual(fp_a, engine_fingerprint(fp_dir))
            (fp_dir / 'requirements.txt').write_bytes(b'v2-requirements')
            self.assertNotEqual(fp_a, engine_fingerprint(fp_dir))

            repo_layout = root / 'repo_layout'
            (repo_layout / 'scripts').mkdir(parents=True)
            (repo_layout / 'submissions').mkdir()
            (repo_layout / 'docs').mkdir()
            for rel in ('svg_v1.py', 'render_probe.py', 'acceptance.py'):
                (repo_layout / 'scripts' / rel).write_bytes(b'v1-' + rel.encode())
            (repo_layout / 'requirements.txt').write_bytes(b'v1-requirements.txt')
            self.assertEqual(engine_fingerprint(repo_layout), fp_a)
            self.assertEqual(engine_fingerprint(repo_layout / 'scripts'), fp_a)
            self.assertEqual(engine_fingerprint(), engine_fingerprint(ROOT))
            self.assertEqual(engine_fingerprint(), engine_fingerprint(ROOT / 'scripts'))

    def test_mcode_matches_m_plan_day_night_and_global(self):
        from ppm import CLIENT_PLANS

        mcode_plans = CLIENT_PLANS['mcode']
        for pid in (
            'minimax_m_plan_go_cn_day',
            'minimax_m_plan_go_cn_night',
            'minimax_m_plan_build_cn_annual_day',
            'minimax_m_plan_build_cn_annual_night',
            'minimax_m_plan_scale_cn_night',
            'minimax_m_plan_build_global_offpeak',
            'minimax_m_plan_build_global_peak',
        ):
            self.assertIn(pid, mcode_plans)

        conventions = {
            'updatedAt': '2026-12-29',
            'standardTokenMix': {'input': 0.025, 'cache': 0.97, 'output': 0.005},
        }
        csv_rows = [
            dict(
                plan_id='minimax_m4_api', plan_name='MiniMax M4 API', billing='metered',
                price_usd='', served_model='minimax-m4', monthly_tokens='',
                real_usd_per_mtok='0.084', unmetered='', promo_until='',
                confidence='high',
                decision_note='标价 cached 0.05/in 0.8/out 3.1 × 项目统一标准负载 97.0%/2.50%/0.50%',
                workload='standard', data_date='2026-12-03',
            ),
            dict(
                plan_id='minimax_m_plan_build_cn_day', plan_name='MiniMax M Plan Build (CN) 日间',
                billing='subscription', price_usd='69.19', served_model='minimax-m4',
                monthly_tokens='1952200000', real_usd_per_mtok='0.03544',
                unmetered='', promo_until='', confidence='medium', decision_note='',
                workload='standard', data_date='2026-12-17~2026-12-18',
            ),
            dict(
                plan_id='minimax_m_plan_build_cn_night', plan_name='MiniMax M Plan Build (CN) 夜间',
                billing='subscription', price_usd='69.19', served_model='minimax-m4',
                monthly_tokens='3904500000', real_usd_per_mtok='0.01772',
                unmetered='', promo_until='', confidence='medium', decision_note='',
                workload='standard', data_date='2026-12-17~2026-12-18',
            ),
        ]
        with TemporaryDirectory() as tmp:
            data = Path(tmp) / 'data'
            data.mkdir()
            (data / 'conventions.json').write_text(json.dumps(conventions), encoding='utf8')
            with (data / 'adopted.csv').open('w', encoding='utf-8-sig', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(csv_rows[0]))
                w.writeheader()
                w.writerows(csv_rows)
            sample = dict(batch()[0], model='minimax-m4', harness='mcode', qualified=True)
            out = report([sample], Path(tmp))
        ranked_plans = {r['plan'] for r in out['ranked']}
        self.assertEqual(
            ranked_plans,
            {'minimax_m_plan_build_cn_day', 'minimax_m_plan_build_cn_night'},
        )
        self.assertEqual(out['projections'], [])

    def test_claude_56_parity_fallback_and_retirement(self):
        conventions = {
            'updatedAt': '2026-12-30',
            'anthropicTokenMix': {'input': 0, 'cache': 0.97, 'cacheWrite': 0.025, 'output': 0.005},
        }
        fieldnames = [
            'plan_id', 'plan_name', 'billing', 'price_usd', 'served_model',
            'monthly_tokens', 'real_usd_per_mtok', 'unmetered', 'promo_until',
            'confidence', 'decision_note', 'workload', 'data_date',
        ]

        def base_rows():
            return [
                dict(
                    plan_id='anthropic_opus55_api', plan_name='Opus 5.5 API', billing='metered',
                    price_usd='', served_model='claude-opus-5.5', monthly_tokens='',
                    real_usd_per_mtok='0.419', unmetered='', promo_until='', confidence='high',
                    decision_note='标价 cached 0.2/in 4.0/out 20.0、缓存写(5m) $5 × Anthropic 统一负载',
                    workload='anthropic', data_date='2026-10-01',
                ),
                dict(
                    plan_id='anthropic_opus56_api', plan_name='Opus 5.6 API', billing='metered',
                    price_usd='', served_model='claude-opus-5.6', monthly_tokens='',
                    real_usd_per_mtok='0.419', unmetered='', promo_until='', confidence='high',
                    decision_note='标价 cached 0.2/in 4.0/out 20.0、缓存写(5m) $5 × Anthropic 统一负载',
                    workload='anthropic', data_date='2026-12-22',
                ),
                dict(
                    plan_id='anthropic_sonnet55_api', plan_name='Sonnet 5.5 API', billing='metered',
                    price_usd='', served_model='claude-sonnet-5.5', monthly_tokens='',
                    real_usd_per_mtok='0.2095', unmetered='', promo_until='', confidence='high',
                    decision_note='标价 cached 0.1/in 2.0/out 10.0、缓存写(5m) $2.5 × Anthropic 统一负载',
                    workload='anthropic', data_date='2026-10-01',
                ),
                dict(
                    plan_id='anthropic_sonnet56_api', plan_name='Sonnet 5.6 API', billing='metered',
                    price_usd='', served_model='claude-sonnet-5.6', monthly_tokens='',
                    real_usd_per_mtok='0.2095', unmetered='', promo_until='', confidence='high',
                    decision_note='标价 cached 0.1/in 2.0/out 10.0、缓存写(5m) $2.5 × Anthropic 统一负载',
                    workload='anthropic', data_date='2026-12-22',
                ),
                dict(
                    plan_id='claude_pro', plan_name='Claude Pro', billing='subscription',
                    price_usd='20', served_model='claude-opus-5.5', monthly_tokens='3046000000',
                    real_usd_per_mtok='0.006566', unmetered='', promo_until='', confidence='high',
                    decision_note='', workload='anthropic', data_date='2026-11-10',
                ),
                dict(
                    plan_id='claude_pro', plan_name='Claude Pro', billing='subscription',
                    price_usd='20', served_model='claude-opus-5.6', monthly_tokens='3046000000',
                    real_usd_per_mtok='0.006566', unmetered='', promo_until='', confidence='low',
                    decision_note='', workload='anthropic', data_date='2026-12-29',
                ),
                dict(
                    plan_id='claude_max_5x', plan_name='Claude Max 5x', billing='subscription',
                    price_usd='100', served_model='claude-opus-5.5', monthly_tokens='18334000000',
                    real_usd_per_mtok='0.005454', unmetered='', promo_until='', confidence='medium',
                    decision_note='', workload='anthropic', data_date='2026-10-03',
                ),
                dict(
                    plan_id='claude_max_20x', plan_name='Claude Max 20x', billing='subscription',
                    price_usd='200', served_model='claude-opus-5.5', monthly_tokens='31538000000',
                    real_usd_per_mtok='0.006342', unmetered='', promo_until='', confidence='medium',
                    decision_note='', workload='anthropic', data_date='2026-09-30',
                ),
                dict(
                    plan_id='claude_team', plan_name='Claude Team', billing='subscription',
                    price_usd='125', served_model='claude-opus-5.5', monthly_tokens='12605000000',
                    real_usd_per_mtok='0.009917', unmetered='', promo_until='', confidence='low',
                    decision_note='', workload='anthropic', data_date='2026-10-06',
                ),
                # Third-party pool must NEVER be extrapolated.
                dict(
                    plan_id='devin_max', plan_name='Devin Max', billing='subscription',
                    price_usd='200', served_model='claude-opus-5.5', monthly_tokens='1909000000',
                    real_usd_per_mtok='0.104767', unmetered='', promo_until='', confidence='low',
                    decision_note='', workload='anthropic', data_date='2026-11-24',
                ),
                dict(
                    plan_id='claude_pro', plan_name='Claude Pro', billing='subscription',
                    price_usd='20', served_model='claude-sonnet-5.5', monthly_tokens='3826000000',
                    real_usd_per_mtok='0.005227', unmetered='', promo_until='', confidence='high',
                    decision_note='', workload='anthropic', data_date='2026-11-10',
                ),
                dict(
                    plan_id='claude_pro', plan_name='Claude Pro', billing='subscription',
                    price_usd='20', served_model='claude-sonnet-5.6', monthly_tokens='3826000000',
                    real_usd_per_mtok='0.005227', unmetered='', promo_until='', confidence='low',
                    decision_note='', workload='anthropic', data_date='2026-12-29',
                ),
                dict(
                    plan_id='claude_max_5x', plan_name='Claude Max 5x', billing='subscription',
                    price_usd='100', served_model='claude-sonnet-5.5', monthly_tokens='36668000000',
                    real_usd_per_mtok='0.002727', unmetered='', promo_until='', confidence='medium',
                    decision_note='', workload='anthropic', data_date='2026-10-03',
                ),
                dict(
                    plan_id='claude_max_20x', plan_name='Claude Max 20x', billing='subscription',
                    price_usd='200', served_model='claude-sonnet-5.5', monthly_tokens='63076000000',
                    real_usd_per_mtok='0.003171', unmetered='', promo_until='', confidence='medium',
                    decision_note='', workload='anthropic', data_date='2026-09-30',
                ),
            ]

        def run_with(rows):
            with TemporaryDirectory() as tmp:
                data = Path(tmp) / 'data'
                data.mkdir()
                (data / 'conventions.json').write_text(json.dumps(conventions), encoding='utf8')
                with (data / 'adopted.csv').open('w', encoding='utf-8-sig', newline='') as f:
                    w = csv.DictWriter(f, fieldnames=fieldnames)
                    w.writeheader()
                    w.writerows(rows)
                entries = [
                    dict(batch()[0], sample='alice_20261230T000001Z', model='claude-opus-5.6', harness='claude-code', qualified=True),
                    dict(batch()[0], sample='alice_20261230T000002Z', model='claude-sonnet-5.6', harness='claude-code', qualified=True),
                ]
                return report(entries, Path(tmp))

        # 1. Happy path: derives official Claude tiers for Opus 5.6 & Sonnet 5.6, never third-party.
        out = run_with(base_rows())
        opus_rows = {r['plan']: r for r in out['ranked'] if r['group'][0] == 'claude-opus-5.6'}
        sonnet_rows = {r['plan']: r for r in out['ranked'] if r['group'][0] == 'claude-sonnet-5.6'}
        self.assertEqual(set(opus_rows), {'claude_pro', 'claude_max_5x', 'claude_max_20x', 'claude_team'})
        self.assertEqual(set(sonnet_rows), {'claude_pro', 'claude_max_5x', 'claude_max_20x'})
        self.assertEqual(out['projections'], [])
        self.assertNotIn('quota_note', opus_rows['claude_pro'])
        for pid, expected_mtok in (
            ('claude_max_5x', 18334000000.0),
            ('claude_max_20x', 31538000000.0),
            ('claude_team', 12605000000.0),
        ):
            self.assertEqual(opus_rows[pid]['monthly_tokens'], expected_mtok)
            self.assertEqual(opus_rows[pid]['confidence'], 'low')
            self.assertIn('claude-opus-5.5', opus_rows[pid]['quota_note'])
        self.assertEqual(sonnet_rows['claude_max_5x']['monthly_tokens'], 36668000000.0)
        self.assertEqual(sonnet_rows['claude_max_20x']['monthly_tokens'], 63076000000.0)
        self.assertIn('claude-sonnet-5.5', sonnet_rows['claude_max_20x']['quota_note'])

        # 2. Automatic retirement: an upstream row for claude_max_5x wins and suppresses fallback.
        retired_rows = base_rows() + [dict(
            plan_id='claude_max_5x', plan_name='Claude Max 5x', billing='subscription',
            price_usd='100', served_model='claude-opus-5.6', monthly_tokens='20000000000',
            real_usd_per_mtok='0.005', unmetered='', promo_until='', confidence='high',
            decision_note='', workload='anthropic', data_date='2026-12-30',
        )]
        out_retired = run_with(retired_rows)
        opus_retired = {r['plan']: r for r in out_retired['ranked'] if r['group'][0] == 'claude-opus-5.6'}
        self.assertEqual(opus_retired['claude_max_5x']['monthly_tokens'], 20000000000.0)
        self.assertNotIn('quota_note', opus_retired['claude_max_5x'])
        self.assertIn('quota_note', opus_retired['claude_max_20x'])

        # 3. Fail-closed negative cases: any parity mismatch blocks derivation for Opus 5.6.
        def mutate_opus(fn):
            rows = base_rows()
            fn(rows)
            return rows

        negative_cases = {
            'anchor quota mismatch': lambda rs: next(
                r for r in rs if r['plan_id'] == 'claude_pro' and r['served_model'] == 'claude-opus-5.6'
            ).update(monthly_tokens='3000000000'),
            'anchor missing': lambda rs: rs.remove(next(
                r for r in rs if r['plan_id'] == 'claude_pro' and r['served_model'] == 'claude-opus-5.6'
            )),
            'anchor promo_until': lambda rs: next(
                r for r in rs if r['plan_id'] == 'claude_pro' and r['served_model'] == 'claude-opus-5.6'
            ).update(promo_until='2027-01-01'),
            'metered price differs': lambda rs: next(
                r for r in rs if r['plan_id'] == 'anthropic_opus56_api'
            ).update(
                real_usd_per_mtok='0.838',
                decision_note='标价 cached 0.4/in 8.0/out 40.0、缓存写(5m) $10 × Anthropic 统一负载',
            ),
            'extra scaled metered tier on 5.6': lambda rs: rs.append(dict(
                plan_id='anthropic_opus56_peak_api', plan_name='Opus 5.6 Peak API', billing='metered',
                price_usd='', served_model='claude-opus-5.6', monthly_tokens='',
                real_usd_per_mtok='0.838', unmetered='', promo_until='', confidence='high',
                decision_note='标价 cached 0.4/in 8.0/out 40.0、缓存写(5m) $10 × Anthropic 统一负载',
                workload='anthropic', data_date='2026-12-22',
            )),
            'unverified extra metered row on 5.6': lambda rs: rs.append(dict(
                plan_id='anthropic_opus56_bad_api', plan_name='Opus 5.6 Bad API', billing='metered',
                price_usd='', served_model='claude-opus-5.6', monthly_tokens='',
                real_usd_per_mtok='0.419', unmetered='', promo_until='', confidence='high',
                decision_note='unparseable note',
                workload='anthropic', data_date='2026-12-22',
            )),
            'anchor fraction string fee rejected': lambda rs: next(
                r for r in rs if r['plan_id'] == 'claude_pro' and r['served_model'] == 'claude-opus-5.6'
            ).update(price_usd='40/2'),
            'malformed zero-denominator quota does not crash report': lambda rs: next(
                r for r in rs if r['plan_id'] == 'claude_pro' and r['served_model'] == 'claude-opus-5.6'
            ).update(monthly_tokens='1/0'),
            'missing None workload on both anchors does not crash report': lambda rs: [
                r.update(workload=None)
                for r in rs
                if r['plan_id'] == 'claude_pro' and r['served_model'] in ('claude-opus-5.5', 'claude-opus-5.6')
            ],
        }
        for name, mutator in negative_cases.items():
            with self.subTest(name=name):
                neg_out = run_with(mutate_opus(mutator))
                opus_plans = {r['plan'] for r in neg_out['ranked'] if r['group'][0] == 'claude-opus-5.6'}
                self.assertTrue(opus_plans <= {'claude_pro'}, opus_plans)
                # Unrelated Sonnet 5.6 derivation stays healthy even when Opus rows are malformed.
                sonnet_plans = {r['plan'] for r in neg_out['ranked'] if r['group'][0] == 'claude-sonnet-5.6'}
                self.assertEqual(sonnet_plans, {'claude_pro', 'claude_max_5x', 'claude_max_20x'})

        # Direct check for DictReader None workload and non-float/zero-denominator values.
        from ppm import _valid_parity_plan
        self.assertIsNone(_valid_parity_plan(
            {'workload': None, 'confidence': 'high', 'monthly_tokens': '100', 'price_usd': '20'},
            conventions,
        ))
        self.assertIsNone(_valid_parity_plan(
            {'workload': 'anthropic', 'confidence': 'high', 'monthly_tokens': '1/0', 'price_usd': '20'},
            conventions,
        ))
        self.assertIsNone(_valid_parity_plan(
            {'workload': 'anthropic', 'confidence': 'high', 'monthly_tokens': '100', 'price_usd': '40/2'},
            conventions,
        ))

    def test_real_data(self):
        root = Path('.rap')
        if not root.exists():
            self.skipTest('optional upstream checkout')
        _, p, r = upstream(root)
        entries = [dict(s, model=model, harness='agy-cli', qualified=True) for model in p for s in batch()]
        out = report(entries, root)
        self.assertTrue(out['ranked'])
        self.assertTrue(out['skipped'])
        entries[0]['usage']['input'] = None
        entries[0]['qualified'] = False
        entries[0]['reasons'] = ['计量不完整']
        self.assertIn(entries[0]['sample'], report(entries, root)['gallery'])
