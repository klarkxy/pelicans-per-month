import contextlib
import csv
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from build_site import preview, preview_svg, render
from ppm import check_html, confidence, estimate, report, samples, upstream

ROOT = Path(__file__).resolve().parent

C = {'standardTokenMix': dict(input=.025, cache=.97, output=.005)}
P = dict(workload='standard', unmetered='', promo_until='', price_usd='20',
         monthly_tokens='1000000', confidence='high', data_date='2026-12-25')
R = {((2, .2, 0, 10), 'high')}
HTML = b'<html><body style="margin:0"><svg xmlns="http://www.w3.org/2000/svg" width="1200" height="900" viewBox="0 0 1200 900"><path d="M0 0"/></svg></body></html>'


def batch(n=5, k=2):
    return [dict(author=str(i % k), duration_ms=1000, model='test', harness='cli', effort='high',
                 setup='clean', sample=str(i),
                 usage=dict(input=100, cache_read=0, cache_write=0, output=100))
            for i in range(n)]


@patch.dict('ppm.CLIENT_PLANS', {'cli': {'p1', 'example', 'p_named', 'p_blank', 'p_space', 'p_missing'}})
class Tests(unittest.TestCase):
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
        self.assertEqual(r['samples'], ['0', '1', '2', '3', '4'])
        self.assertEqual(tuple(r['standard_mix']), (.025, .97, 0, .005))

    def test_scale_invariant_exact_ppm_and_iqr_boundary(self):
        # 10x scaled weights (0.1,0.01,0,0.7) vs (1,0.1,0,7): exact integer PPM & exact 50% IQR boundary
        plan = dict(P, monthly_tokens='10000')
        b_int = batch(5, 2)
        for s in b_int:
            s['usage'] = dict(input=8, cache_read=7, cache_write=0, output=1)
        r_small = estimate(b_int, plan, C, {((0.1, 0.01, 0, 0.7), 'high')})
        r_large = estimate(b_int, plan, C, {((1, 0.1, 0, 7), 'high')})
        self.assertEqual(r_small['ppm'], 100)
        self.assertEqual(r_large['ppm'], 100)
        self.assertEqual(r_small['per_usd'], r_large['per_usd'])

        # Exact IQR == 0.5 * median boundary: costs proportional to [3, 3, 4, 5, 5] must NOT demote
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
        # IQR demotes high->medium, medium->low, and floors at low(1)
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
        # Upstream 'gallery' confidence must be rejected in estimate() and report()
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

    def test_submission(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = root / 'alice_20261226T091703Z'
            d.mkdir()
            m = batch()[0]
            del m['author'], m['sample']
            m.update(version='1', spec='v1')
            (d / 'pelican.html').write_bytes(HTML)
            (d / 'metadata.json').write_text(json.dumps(m), encoding='utf8')
            row, = samples(root)
            self.assertEqual(row['author'], 'alice')
            self.assertEqual(row['setup'], 'clean')
            self.assertEqual(len(row['checks']), 14)
            self.assertNotIn('旧版作品', row['reasons'])
            self.assertNotIn('非纯净环境', row['reasons'])

            # custom setup is accepted into gallery with reason 非纯净环境
            m_custom = dict(m, setup='custom')
            (d / 'metadata.json').write_text(json.dumps(m_custom), encoding='utf8')
            row_custom, = samples(root)
            self.assertEqual(row_custom['setup'], 'custom')
            self.assertFalse(row_custom['qualified'])
            self.assertIn('非纯净环境', row_custom['reasons'])

            # invalid or missing setup is rejected
            for bad_setup in ('dirty', '', 'CLEAN', None, 123, True):
                with self.subTest(bad_setup=bad_setup):
                    (d / 'metadata.json').write_text(json.dumps(dict(m, setup=bad_setup)), encoding='utf8')
                    with self.assertRaisesRegex(ValueError, 'setup'):
                        list(samples(root))
            m_no_setup = {k: v for k, v in m.items() if k != 'setup'}
            (d / 'metadata.json').write_text(json.dumps(m_no_setup), encoding='utf8')
            with self.assertRaises(ValueError):
                list(samples(root))

            # v2 is rejected
            m_v2 = dict(m, spec='v2')
            (d / 'metadata.json').write_text(json.dumps(m_v2), encoding='utf8')
            with self.assertRaises(ValueError):
                list(samples(root))

            # negative usage is rejected
            m['usage']['input'] = -1
            (d / 'metadata.json').write_text(json.dumps(m), encoding='utf8')
            with self.assertRaises(ValueError):
                list(samples(root))

    def test_custom_setup_excluded_from_report(self):
        # Even if marked qualified=True directly, setup='custom' or missing 'setup' cannot enter ranked or raise confidence
        clean_rows = [dict(s, qualified=True) for s in batch(4, 2)]
        missing_setup = {k: v for k, v in dict(batch(1)[0], author='4', sample='missing_setup_0',
                                               qualified=True, reasons=[]).items() if k != 'setup'}
        custom_rows = [
            dict(batch(1)[0], author='2', sample='custom_0', setup='custom', qualified=False, reasons=['非纯净环境']),
            dict(batch(1)[0], author='3', sample='custom_1', setup='custom', qualified=True, reasons=[]),
            missing_setup,
        ]
        plans = {'test': [dict(P, plan_id='p1', plan_name='Plan One')]}
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out = report(clean_rows + custom_rows, None)
        self.assertEqual(out['estimates'], [])
        self.assertEqual(len(out['ranked']), 1)
        self.assertEqual(out['ranked'][0]['n'], 4)
        self.assertEqual(out['ranked'][0]['authors'], 2)
        self.assertEqual(out['ranked'][0]['confidence'], 'low')
        self.assertEqual(len(out['works']), 7)
        self.assertEqual(set(out['gallery']), {'custom_0', 'custom_1', 'missing_setup_0'})

        # Single clean sample ranks as low (1/1), whereas custom/missing setup stay in gallery
        one_clean = [dict(batch(1, 1)[0], qualified=True)]
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out_one = report(one_clean + custom_rows, None)
        self.assertEqual(out_one['estimates'], [])
        self.assertEqual(len(out_one['ranked']), 1)
        self.assertEqual((out_one['ranked'][0]['n'], out_one['ranked'][0]['authors'], out_one['ranked'][0]['confidence']),
                         (1, 1, 'low'))
        self.assertEqual(set(out_one['gallery']), {'custom_0', 'custom_1', 'missing_setup_0'})
        with TemporaryDirectory() as tmp:
            shutil.copy(ROOT / 'site.html', Path(tmp) / 'site.html')
            one_entry = dict(one_clean[0], sample='alice_20261226T091708Z', author='alice',
                             checks={'scene': None}, reasons=[])
            out_one_card = dict(out_one, ranked=[dict(out_one['ranked'][0], samples=[one_entry['sample']])])
            with contextlib.chdir(tmp):
                page_one = render(out_one_card, [one_entry], 'main')
            self.assertIn('<td>1 / 1</td><td>low</td>', page_one)
            self.assertIn('已参与排名', page_one)

    def test_uniform_gallery_schema_on_iqr_demotion(self):
        rows = [dict(s, qualified=True) for s in batch(3, 1)]
        rows[2]['usage']['output'] = 10000  # high variance -> floors at low(1) and stays ranked
        unqual = dict(batch(1)[0], sample='unqual_0', qualified=False)
        no_sub = [dict(batch(1)[0], sample='no_sub_0', model='other', qualified=True)]
        plans = {'test': [dict(P, plan_id='example', plan_name='Example Plan')]}
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out = report(rows + [unqual] + no_sub, None)
        self.assertEqual(out['estimates'], [])
        self.assertEqual(len(out['ranked']), 1)
        self.assertEqual((out['ranked'][0]['plan'], out['ranked'][0]['plan_name'], out['ranked'][0]['confidence'],
                          out['ranked'][0]['n'], out['ranked'][0]['authors']),
                         ('example', 'Example Plan', 'low', 3, 1))
        self.assertTrue(all(isinstance(item, str) for item in out['gallery']))
        self.assertEqual(set(out['gallery']), {'unqual_0'})
        self.assertEqual(len(out['skipped']), 1)
        self.assertEqual(out['skipped'][0]['group'], ('other', 'cli', 'high'))
        self.assertEqual(out['skipped'][0]['reason'], 'no subscription')

    def test_upstream_patterns_and_scale_invariant_dedup(self):
        conventions = {
            'updatedAt': '2026-12-25',
            'standardTokenMix': {'input': 0.025, 'cache': 0.97, 'output': 0.005},
            'anthropicTokenMix': {'cache': 0.97, 'cacheWrite': 0.025, 'output': 0.005},
            'brokenTokenMix': {'input': 0.5, 'cache': 0.9, 'output': 0.5},
        }
        csv_rows = [
            # Subscription row so plans is non-empty
            dict(plan_id='ds_plan', plan_name='DeepSeek Plan', billing='subscription', price_usd='20',
                 served_model='deepseek-v4-flash', monthly_tokens='1000000', real_usd_per_mtok='0.02',
                 unmetered='', promo_until='', confidence='high', decision_note='', workload='standard',
                 data_date='2026-12-25'),
            # Pattern 1 proportional peak/offpeak with different confidence -> keep smallest out & min confidence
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
            # Exact rational dedup: 0.001/1/5.12 vs 0.005/5/25.6 (float round(9) would split 0.000195313 vs 0.000195312!)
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
            # Pattern 2 (deepseek-v4.1-flash style) proportional peak/offpeak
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
            # Pattern 2 with optional 5m cache write
            dict(plan_id='p2_cw', plan_name='P2 CW', billing='metered', price_usd='',
                 served_model='p2-cache-write', monthly_tokens='', real_usd_per_mtok='0.419',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='官方美元标价 cached/input/output=$0.2/$4.0/$20.0、缓存写(5m) $5',
                 workload='anthropic', data_date='2026-12-25'),
            # Unparsed 缓存写 mention must be skipped
            dict(plan_id='unparsed_cw', plan_name='Unparsed CW', billing='metered', price_usd='',
                 served_model='unparsed-cw-model', monthly_tokens='', real_usd_per_mtok='0.00966',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='官方美元标价 cached/input/output=$0.003/$0.15/$0.60（另含缓存写费用）',
                 workload='standard', data_date='2026-12-25'),
            # Malformed TokenMix row must be skipped without crashing upstream()
            dict(plan_id='broken_mix', plan_name='Broken Mix', billing='metered', price_usd='',
                 served_model='broken-mix-model', monthly_tokens='', real_usd_per_mtok='0.5',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.1/in 1.0/out 5.0 × 异常负载',
                 workload='broken', data_date='2026-12-25'),
            # Upstream 'gallery' confidence must be ignored
            dict(plan_id='gal_conf', plan_name='Gallery Conf', billing='metered', price_usd='',
                 served_model='gallery-conf-model', monthly_tokens='', real_usd_per_mtok='0.294',
                 unmetered='', promo_until='', confidence='gallery',
                 decision_note='标价 cached 0.2/in 2.0/out 10.0 × 项目统一标准负载',
                 workload='standard', data_date='2026-12-25'),
            # Pattern 1 with 5m cache write
            dict(plan_id='claude_api', plan_name='Claude API', billing='metered', price_usd='',
                 served_model='claude-opus-5.5', monthly_tokens='', real_usd_per_mtok='0.419',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='标价 cached 0.2/in 4.0/out 20.0、缓存写(5m) $5 × Anthropic 统一负载',
                 workload='anthropic', data_date='2026-12-25'),
            # Pattern 2 with wrong real_usd_per_mtok -> must be rejected by dot verification
            dict(plan_id='bad_math', plan_name='Bad', billing='metered', price_usd='',
                 served_model='bad-model', monthly_tokens='', real_usd_per_mtok='0.999',
                 unmetered='', promo_until='', confidence='high',
                 decision_note='官方美元标价 cached/input/output=$0.003/$0.15/$0.60，套项目统一标准负载。',
                 workload='standard', data_date='2026-12-25'),
            # Non-proportional tiers -> must NOT collapse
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

    def test_cache_write_filtering(self):
        # Single poisoned sample with cache_write > 0 does not poison 5-sample group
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

        # Filtering updates authors accurately in report() and still enters ranked
        rows = [dict(s, qualified=True) for s in batch(6, 2)]
        # Make author '0' have 4 clean samples and author '1' have 2 poisoned samples
        for s in rows:
            s['author'] = '0'
        rows[4]['author'] = '1'
        rows[5]['author'] = '1'
        rows[4]['usage']['cache_write'] = 10
        rows[5]['usage']['cache_write'] = 20
        plans = {'test': [dict(P, plan_id='p1', plan_name='Plan One')]}
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out = report(rows, None)
        self.assertEqual(out['estimates'], [])
        self.assertEqual(len(out['ranked']), 1)
        self.assertEqual(out['ranked'][0]['n'], 4)
        self.assertEqual(out['ranked'][0]['authors'], 1)
        self.assertEqual(out['ranked'][0]['confidence'], 'low')
        self.assertEqual(out['ranked'][0]['plan_name'], 'Plan One')

        # Even 1 remaining cache_write == 0 sample still ranks cleanly
        b_one_left = [dict(s, qualified=True) for s in batch(2, 2)]
        b_one_left[1]['usage']['cache_write'] = 10
        r_one = estimate(b_one_left, P, C, R)
        self.assertEqual((r_one['n'], r_one['authors'], r_one['confidence'], r_one['ranked']),
                         (1, 1, 'low', True))
        self.assertEqual(r_one['samples'], ['0'])

        # 0 usable samples left -> ValueError('unpriced cache writes') + n=0, authors=0 in report()
        b_small = [dict(s, qualified=True) for s in batch(2, 2)]
        b_small[0]['usage']['cache_write'] = 1
        b_small[1]['usage']['cache_write'] = 1
        with self.assertRaisesRegex(ValueError, 'unpriced cache writes'):
            estimate(b_small, P, C, R)
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            out_skip = report(b_small, None)
        self.assertEqual(out_skip['ranked'], [])
        self.assertEqual(out_skip['skipped'][0]['reason'], 'unpriced cache writes')
        self.assertEqual(out_skip['skipped'][0]['n'], 0)
        self.assertEqual(out_skip['skipped'][0]['authors'], 0)

        # Single sample with cache_write > 0 skips with 'unpriced cache writes'
        b_single_cw = [dict(batch(1, 1)[0], qualified=True)]
        b_single_cw[0]['usage']['cache_write'] = 5
        with self.assertRaisesRegex(ValueError, 'unpriced cache writes'):
            estimate(b_single_cw, P, C, R)

        # When write weight w[2] > 0, cache_write samples are kept and priced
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

    def test_build_site_previews_formatting_and_tokens(self):
        # preview_svg sanitizes text nodes and outputs UTF-8 SVG bytes
        raw_with_desc = HTML.replace(b'<path d="M0 0"/>', b'<desc>secret</desc><path d="M0 0"/>')
        svg_bytes = preview_svg(raw_with_desc)
        self.assertIsInstance(svg_bytes, bytes)
        self.assertTrue(svg_bytes.startswith(b'<svg'))
        self.assertIn(b'xmlns="http://www.w3.org/2000/svg"', svg_bytes)
        self.assertNotIn(b'secret', svg_bytes)
        self.assertTrue(preview(raw_with_desc).startswith('data:image/svg+xml;base64,'))

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy(ROOT / 'site.html', root / 'site.html')
            sample_id = 'alice_20261226T091703Z'
            sdir = root / 'submissions' / sample_id
            sdir.mkdir(parents=True)
            (sdir / 'pelican.html').write_bytes(HTML)
            entry = dict(
                batch(1)[0],
                author='alice',
                sample=sample_id,
                usage=dict(input=12345, cache_read=0, cache_write=None, output=67890),
                checks={'scene': None, 'rim': '缺少辐条'},
                reasons=['验收未全过'],
            )
            ranked_row = dict(
                group=['model', 'cli', 'high'],
                plan='plan_id_1',
                plan_name='Pro <Plus> @ENTRIES@',
                ppm=1234, usd=20, per_usd=61.7, pph=40.5, n=5, authors=2, confidence='medium',
            )
            rep = dict(ranked=[ranked_row], estimates=[], skipped=[])

            with contextlib.chdir(root):
                # Separate preview files mode
                preview_dir = root / '_site' / 'previews'
                page = render(rep, [entry], '@RANK@', preview_dir=preview_dir)
                svg_file = preview_dir / f'{sample_id}.svg'
                self.assertTrue(svg_file.is_file())
                self.assertEqual(svg_file.read_bytes(), preview_svg(HTML))
                self.assertIn(f'<img loading="lazy" alt="作品预览" src="previews/{sample_id}.svg">', page)
                self.assertNotIn('data:image/svg+xml;base64,', page)
                self.assertIn('Pro &lt;Plus&gt; @ENTRIES@', page)
                self.assertIn('tree/@RANK@', page)  # single-pass: @RANK@ in upstream is NOT re-expanded
                self.assertIn('输入 12,345 · 缓存读 0 · 缓存写 — · 输出 67,890', page)
                self.assertIn('PPM v1 /', page)
                self.assertIn("img-src 'self' data:", page)
                self.assertIn('理论跨套餐映射', page)
                self.assertIn('medium（5 份 / 2 作者）', page)
                self.assertNotIn('旧版', page)

                # Empty leaderboard fallback mentions single-sample threshold
                page_empty = render(dict(ranked=[], estimates=[], skipped=[]), [], 'main')
                self.assertIn('只需 1 份纯净环境', page_empty)
                self.assertIn('置信度档位会如实标出', page_empty)

                # Backward-compatible 3-arg call (preview_dir=None)
                page_inline = render(rep, [entry], 'abc123')
                self.assertIn('data:image/svg+xml;base64,', page_inline)

                # Missing pelican.html omits <img>
                (sdir / 'pelican.html').unlink()
                page_no_img = render(rep, [entry], 'abc123')
                self.assertNotIn('<img ', page_no_img)

                # Whitespace plan_name falls back to plan_id in table(); excluded cache_write sample status in card()
                included = dict(
                    batch(1)[0],
                    author='alice',
                    model='test',
                    harness='cli',
                    effort='high',
                    sample='alice_20261226T091704Z',
                    usage=dict(input=100, cache_read=0, cache_write=0, output=100),
                    checks={'scene': None},
                    reasons=[],
                )
                excluded_cw = dict(
                    batch(1)[0],
                    author='bob',
                    model='test',
                    harness='cli',
                    effort='high',
                    sample='bob_20261226T091705Z',
                    usage=dict(input=100, cache_read=0, cache_write=50, output=100),
                    checks={'scene': None},
                    reasons=[],
                )
                rep_cw = dict(
                    ranked=[dict(
                        group=['test', 'cli', 'high'],
                        plan='fallback_plan_id',
                        plan_name='   ',
                        samples=['alice_20261226T091704Z'],
                        ppm=500, usd=20, per_usd=25.0, pph=100.0, n=5, authors=2, confidence='medium',
                    )],
                    estimates=[],
                    skipped=[],
                )
                page_cw = render(rep_cw, [included, excluded_cw], 'main')
                self.assertIn('<strong>fallback_plan_id</strong>', page_cw)
                self.assertIn('cli · high · 纯净环境 · @alice', page_cw)
                self.assertIn('已参与排名', page_cw)
                self.assertIn('仅展出 · 缓存写暂缺费率', page_cw)
                # Ensure bob's card specifically gets 缓存写暂缺费率, not 已参与排名
                bob_card = page_cw[page_cw.index('@bob'):]
                bob_card = bob_card[:bob_card.index('</article>')]
                self.assertIn('仅展出 · 缓存写暂缺费率', bob_card)
                self.assertNotIn('已参与排名', bob_card)

                # Verify custom setup renders 非纯净环境 label and 仅展出 · 非纯净环境 status even when group is ranked
                custom_entry = dict(
                    batch(1)[0],
                    author='carol',
                    model='test',
                    harness='cli',
                    effort='high',
                    setup='custom',
                    sample='carol_20261226T091706Z',
                    usage=dict(input=100, cache_read=0, cache_write=0, output=100),
                    checks={'scene': None},
                    reasons=['非纯净环境'],
                )
                page_setup = render(rep_cw, [included, custom_entry], 'main')
                self.assertIn('cli · high · 纯净环境 · @alice', page_setup)
                self.assertIn('cli · high · 非纯净环境 · @carol', page_setup)
                carol_card = page_setup[page_setup.index('@carol'):]
                carol_card = carol_card[:carol_card.index('</article>')]
                self.assertIn('仅展出 · 非纯净环境', carol_card)
                self.assertNotIn('已参与排名', carol_card)

                # Missing 'setup' key also fails closed as 非纯净环境, never 已参与排名
                missing_setup_entry = {k: v for k, v in included.items() if k != 'setup'}
                missing_setup_entry.update(author='dave', sample='dave_20261226T091707Z', reasons=[])
                rep_no_samples = dict(rep_cw, ranked=[{k: v for k, v in rep_cw['ranked'][0].items() if k != 'samples'}])
                page_missing = render(rep_no_samples, [missing_setup_entry], 'main')
                self.assertIn('cli · high · 非纯净环境 · @dave', page_missing)
                self.assertIn('仅展出 · 非纯净环境', page_missing)
                self.assertNotIn('已参与排名', page_missing)

                # Also verify estimates case for excluded cache_write sample
                rep_cw_est = dict(ranked=[], estimates=rep_cw['ranked'], skipped=[])
                page_cw_est = render(rep_cw_est, [included, excluded_cw], 'main')
                bob_est_card = page_cw_est[page_cw_est.index('@bob'):]
                bob_est_card = bob_est_card[:bob_est_card.index('</article>')]
                self.assertIn('仅展出 · 缓存写暂缺费率', bob_est_card)
                self.assertNotIn('置信度低', bob_est_card)

                # CLI __main__ UTF-8 end-to-end check with Chinese JSON content
                (sdir / 'pelican.html').write_bytes(HTML)
                m = batch(1)[0]
                del m['author'], m['sample']
                m.update(version='1', spec='v1')
                (sdir / 'metadata.json').write_text(json.dumps(m), encoding='utf8')
                (root / 'report.json').write_text(json.dumps(dict(rep, note='中文测试'), ensure_ascii=False), encoding='utf8')
                (root / 'upstream.txt').write_text('main\n', encoding='utf8')
                proc = subprocess.run([sys.executable, str(ROOT / 'build_site.py')],
                                      cwd=root, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertTrue((root / '_site' / 'index.html').is_file())
                self.assertTrue((root / '_site' / 'previews' / f'{sample_id}.svg').is_file())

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
        self.assertIn('0', report(entries, root)['gallery'])
