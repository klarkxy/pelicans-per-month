import json
import math
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from acceptance import BALLS, COLORS, SIDES, TIMES, ball, evaluate, wing
from build_site import preview, preview_svg
from ppm import check_html, report, samples
from test_ppm import C, HTML, P, R, batch

ROOT = Path(__file__).resolve().parent


def _fmt(val):
    return f'{val:.6f}'.rstrip('0').rstrip('.') or '0'


def valid_pelican_html(
    *,
    spokes='<line x1="600" y1="690" x2="600" y2="570" stroke="#111111"/>',
    roads='<line x1="0" y1="810" x2="3600" y2="810" stroke="#111111"/>',
    bill_extra='',
    extra_svg='',
    order=None,
):
    wheel_vals = ';'.join(f'{9 * i} 600 690' for i in TIMES)
    ground_vals = ';'.join(f'{_fmt(-6 * math.pi * i)} 0' for i in TIMES)
    pedal_vals = {
        side: ';'.join(
            f'{_fmt(600 + (2 * j - 1) * 48 * math.cos(i * math.pi / 20))} '
            f'{_fmt(690 + (2 * j - 1) * 48 * math.sin(i * math.pi / 20))}'
            for i in TIMES
        )
        for j, side in enumerate(SIDES)
    }
    wing_vals = {
        side: ';'.join(f'{_fmt(wing(i, j)[0])} {_fmt(wing(i, j)[1])}' for i in TIMES)
        for j, side in enumerate(SIDES)
    }
    ball_vals = {
        name: ';'.join(f'{_fmt(ball(i, j)[0])} {_fmt(ball(i, j)[1])}' for i in TIMES)
        for j, name in enumerate(BALLS)
    }
    nodes = {
        'ground': (
            f'<g id="ground">{roads}'
            f'<animateTransform attributeName="transform" type="translate" dur="6s" '
            f'repeatCount="indefinite" values="{ground_vals}"/></g>'
        ),
        'wheel': (
            f'<g id="wheel"><circle id="rim" cx="600" cy="690" r="120" stroke="#111111" fill="none"/>'
            f'{spokes}<animateTransform attributeName="transform" type="rotate" dur="6s" '
            f'repeatCount="indefinite" values="{wheel_vals}"/></g>'
        ),
        'pelican': (
            f'<g id="pelican"><ellipse id="body-shape" cx="600" cy="420" rx="80" ry="60" fill="#ffffff"/>'
            f'<path id="bill" d="M660 400 L760 420 L660 440 Z" fill="#ee883a"{bill_extra}/></g>'
        ),
        'pedal-left': (
            f'<circle id="pedal-left" cx="0" cy="0" r="10" fill="#111111">'
            f'<animateTransform attributeName="transform" type="translate" dur="6s" '
            f'repeatCount="indefinite" values="{pedal_vals["left"]}"/></circle>'
        ),
        'pedal-right': (
            f'<circle id="pedal-right" cx="0" cy="0" r="10" fill="#111111">'
            f'<animateTransform attributeName="transform" type="translate" dur="6s" '
            f'repeatCount="indefinite" values="{pedal_vals["right"]}"/></circle>'
        ),
        'wing-left': (
            f'<circle id="wing-left" cx="0" cy="0" r="14" fill="#333333">'
            f'<animateTransform attributeName="transform" type="translate" dur="6s" '
            f'repeatCount="indefinite" values="{wing_vals["left"]}"/></circle>'
        ),
        'wing-right': (
            f'<circle id="wing-right" cx="0" cy="0" r="14" fill="#333333">'
            f'<animateTransform attributeName="transform" type="translate" dur="6s" '
            f'repeatCount="indefinite" values="{wing_vals["right"]}"/></circle>'
        ),
        'ball-red': (
            f'<circle id="ball-red" cx="0" cy="0" r="18" fill="{COLORS[0]}">'
            f'<animateTransform attributeName="transform" type="translate" dur="6s" '
            f'repeatCount="indefinite" values="{ball_vals["ball-red"]}"/></circle>'
        ),
        'ball-yellow': (
            f'<circle id="ball-yellow" cx="0" cy="0" r="18" fill="{COLORS[1]}">'
            f'<animateTransform attributeName="transform" type="translate" dur="6s" '
            f'repeatCount="indefinite" values="{ball_vals["ball-yellow"]}"/></circle>'
        ),
        'ball-blue': (
            f'<circle id="ball-blue" cx="0" cy="0" r="18" fill="{COLORS[2]}">'
            f'<animateTransform attributeName="transform" type="translate" dur="6s" '
            f'repeatCount="indefinite" values="{ball_vals["ball-blue"]}"/></circle>'
        ),
    }
    seq = order or list(nodes.keys())
    body = extra_svg + ''.join(nodes[k] for k in seq)
    return (
        '<!doctype html><html><body style="margin:0">'
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="900" viewBox="0 0 1200 900">'
        f'{body}</svg></body></html>'
    ).encode('utf8')


class AcceptanceTests(unittest.TestCase):
    def test_cascade(self):
        # Independent global schedule: first yellow throw is right, not left.
        self.assertEqual(ball(10, 1), (730, 400))
        self.assertEqual(ball(4, 1), (835, 400))
        for turn in range(12):
            j = turn % 3
            i = 10 * turn
            self.assertEqual(ball(i, j), wing(i, turn % 2))
            self.assertEqual(ball(i + 12, j)[1], 80)
            for frame in range(i + 24, i + 31):
                self.assertEqual(ball(frame, j), wing(frame, 1 - turn % 2))
        for j in range(3):
            self.assertEqual(ball(0, j), ball(120, j))

    def test_valid_pelican_passes_all_14(self):
        res = evaluate(check_html(valid_pelican_html()))
        self.assertEqual(len(res), 14)
        self.assertTrue(all(v is None for v in res.values()), res)

    def test_rim_spokes_and_decorative_lines(self):
        # Hub -> rim, reversed rim -> hub, vertical diameter, diagonal diameter
        good_spokes = [
            '<line x1="600" y1="690" x2="600" y2="570" stroke="#111111"/>',
            '<line x1="600" y1="570" x2="600" y2="690" stroke="#111111"/>',
            '<line x1="600" y1="570" x2="600" y2="810" stroke="#111111"/>',
            '<line x1="684.85" y1="774.85" x2="515.15" y2="605.15" stroke="#111111"/>',
            # Decorative malformed/omitted/transformed lines before a valid spoke must NOT abort checking
            '<line x2="10"/><line x1="bad" y1="10%" x2="NaN" y2="inf"/>'
            '<line x1="600" y1="690" x2="600" y2="570" transform="translate(50,0)"/>'
            '<line x1="600" y1="690" x2="720" y2="690" stroke="#111111"/>',
        ]
        for spokes in good_spokes:
            with self.subTest(spokes=spokes):
                res = evaluate(check_html(valid_pelican_html(spokes=spokes)))
                self.assertIsNone(res['rim'], res['rim'])

        # Off-center chords and transformed spokes must fail
        bad_spokes = [
            '<line x1="600" y1="570" x2="720" y2="690" stroke="#111111"/>',
            '<line x1="610" y1="570" x2="610" y2="810" stroke="#111111"/>',
            '<line x1="600" y1="570" x2="600" y2="570" stroke="#111111"/>',
            '<line x1="600" y1="690" x2="600" y2="570" transform="translate(10,0)" stroke="#111111"/>',
            '<line x2="10"/>',
        ]
        for spokes in bad_spokes:
            with self.subTest(spokes=spokes):
                res = evaluate(check_html(valid_pelican_html(spokes=spokes)))
                self.assertIsNotNone(res['rim'])

    def test_road_bounds_and_decorative_lines(self):
        good_roads = [
            '<line x1="0" y1="810" x2="3500" y2="810" stroke="#111111"/>',
            '<line x1="-120" y1="810" x2="3800" y2="810" stroke="#111111"/>',
            # Omitted x1 defaults to 0 in SVG
            '<line y1="810" x2="3500" y2="810" stroke="#111111"/>',
            # Decorative malformed/transformed lines before valid road must NOT abort checking
            '<line x2="50"/><line x1="bad" y1="NaN" x2="10%" y2="810"/>'
            '<line x1="0" y1="810" x2="3600" y2="810" transform="translate(0,20)"/>'
            '<line x1="-50" y1="810" x2="3600" y2="810" stroke="#111111"/>',
        ]
        for roads in good_roads:
            with self.subTest(roads=roads):
                res = evaluate(check_html(valid_pelican_html(roads=roads)))
                self.assertIsNone(res['road'], res['road'])

        bad_roads = [
            '<line x1="1" y1="810" x2="3600" y2="810" stroke="#111111"/>',
            '<line x1="0" y1="810" x2="3499" y2="810" stroke="#111111"/>',
            '<line x1="0" y1="809" x2="3600" y2="809" stroke="#111111"/>',
            '<line x1="3600" y1="810" x2="0" y2="810" stroke="#111111"/>',
            '<line x1="0" y1="810" x2="3600" y2="810" transform="translate(0,10)" stroke="#111111"/>',
        ]
        for roads in bad_roads:
            with self.subTest(roads=roads):
                res = evaluate(check_html(valid_pelican_html(roads=roads)))
                self.assertIsNotNone(res['road'])

    def test_bird_bill_transform_forbidden(self):
        res = evaluate(check_html(valid_pelican_html(bill_extra=' transform="translate(5,0)"')))
        self.assertIsNotNone(res['pelican'])

    def test_scene_forbids_stop_opacity(self):
        grad = '<defs><linearGradient id="g"><stop offset="0" stop-color="#111111" stop-opacity="0.5"/></linearGradient></defs>'
        res = evaluate(check_html(valid_pelican_html(extra_svg=grad)))
        self.assertIsNotNone(res['scene'])

    def test_scene_z_order_balls_after_wings(self):
        base = ['ground', 'wheel', 'pelican', 'pedal-left', 'pedal-right',
                'wing-left', 'wing-right', 'ball-red', 'ball-yellow', 'ball-blue']
        # Swapping wing order is fine as long as all 3 balls come after both wings
        swapped = ['ground', 'wheel', 'pelican', 'pedal-left', 'pedal-right',
                   'wing-right', 'wing-left', 'ball-blue', 'ball-red', 'ball-yellow']
        self.assertIsNone(evaluate(check_html(valid_pelican_html(order=swapped)))['scene'])

        # Any ball placed before any wing must fail scene
        bad_orders = [
            ['ground', 'wheel', 'pelican', 'pedal-left', 'pedal-right',
             'ball-red', 'wing-left', 'wing-right', 'ball-yellow', 'ball-blue'],
            ['ground', 'wheel', 'pelican', 'pedal-left', 'pedal-right',
             'wing-left', 'ball-yellow', 'wing-right', 'ball-red', 'ball-blue'],
            ['ground', 'wheel', 'pelican', 'pedal-left', 'pedal-right',
             'wing-left', 'ball-blue', 'wing-right', 'ball-red', 'ball-yellow'],
        ]
        for seq in bad_orders:
            with self.subTest(order=seq):
                res = evaluate(check_html(valid_pelican_html(order=seq)))
                self.assertIsNotNone(res['scene'])

    def test_cli_clean_errors_and_pass(self):
        script = str(ROOT / 'acceptance.py')
        # Missing CLI arg
        proc = subprocess.run([sys.executable, script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(proc.stderr.strip())
        self.assertNotIn('Traceback', proc.stderr)

        with TemporaryDirectory() as tmp:
            # ParseError
            bad_xml = Path(tmp) / 'bad.html'
            bad_xml.write_text('<html><body><svg><unclosed></svg></body></html>', encoding='utf8')
            proc = subprocess.run([sys.executable, script, str(bad_xml)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertTrue(proc.stderr.strip())
            self.assertNotIn('Traceback', proc.stderr)

            # ValueError from check_html
            bad_html = Path(tmp) / 'script.html'
            bad_html.write_bytes(HTML.replace(b'</svg>', b'<script/></svg>'))
            proc = subprocess.run([sys.executable, script, str(bad_html)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertTrue(proc.stderr.strip())
            self.assertNotIn('Traceback', proc.stderr)

            # Valid 14/14 pelican HTML
            good = Path(tmp) / 'good.html'
            good.write_bytes(valid_pelican_html())
            proc = subprocess.run([sys.executable, script, str(good)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn('14/14', proc.stdout)

    def test_zero_can_exhibit(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp) / 'alice_20261226T150000Z'
            d.mkdir()
            m = batch(1)[0]
            del m['author'], m['sample']
            m.update(spec='v1', version='1', duration_ms=None)
            m['usage']['output'] = None
            (d / 'metadata.json').write_text(json.dumps(m), encoding='utf8')
            (d / 'pelican.html').write_bytes(HTML)
            row, = samples(Path(tmp))
            self.assertEqual(len(row['checks']), 14)
            self.assertTrue(all(row['checks'].values()))
            self.assertFalse(row['qualified'])
            self.assertEqual(row['setup'], 'clean')
            self.assertNotIn('旧版作品', row['reasons'])
            self.assertNotIn('非纯净环境', row['reasons'])
            self.assertTrue(preview(HTML).startswith('data:image/svg+xml;base64,'))
            self.assertTrue(preview_svg(HTML).startswith(b'<svg'))

            # v2 spec must be rejected
            m['spec'] = 'v2'
            (d / 'metadata.json').write_text(json.dumps(m), encoding='utf8')
            with self.assertRaises(ValueError):
                list(samples(Path(tmp)))

    @patch.dict('ppm.CLIENT_PLANS', {'cli': {'example'}})
    def test_clean_vs_custom_setup_qualification(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 4 clean 14/14 samples from 2 authors + 2 custom 14/14 samples from a 3rd author
            specs = [
                ('alice_20261226T150001Z', 'clean', 100, 1000, '1'),
                ('alice_20261226T150002Z', 'clean', 100, 1000, '2'),
                ('bob_20261226T150003Z', 'clean', 100, 1000, '3'),
                ('bob_20261226T150004Z', 'clean', 100, 1000, '4'),
                ('carol_20261226T150005Z', 'custom', 99999, 999999, '5'),
                ('dave_20261226T150006Z', 'custom', 99999, 999999, '6'),
            ]
            for name, setup_val, out_tok, dur, idx in specs:
                d = root / name
                d.mkdir()
                m = batch(1)[0]
                del m['author'], m['sample']
                m.update(spec='v1', version='1', setup=setup_val, duration_ms=dur)
                m['usage']['output'] = out_tok
                (d / 'metadata.json').write_text(json.dumps(m), encoding='utf8')
                # Unique HTML per sample via desc comment to pass duplicate check while staying 14/14
                html = valid_pelican_html(extra_svg=f'<desc>sample-{idx}</desc>')
                (d / 'pelican.html').write_bytes(html)

            rows = list(samples(root))
            by_sample = {r['sample']: r for r in rows}
            self.assertTrue(by_sample['alice_20261226T150001Z']['qualified'])
            self.assertEqual(by_sample['alice_20261226T150001Z']['reasons'], [])
            self.assertFalse(by_sample['carol_20261226T150005Z']['qualified'])
            self.assertEqual(by_sample['carol_20261226T150005Z']['reasons'], ['非纯净环境'])

            plans = {'test': [dict(P, plan_id='example', plan_name='Example Plan')]}
            with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
                out = report(rows, None)
            # custom samples cannot raise n from 4 -> 6 to reach medium, nor shift medians
            self.assertEqual(out['estimates'], [])
            self.assertEqual(len(out['ranked']), 1)
            row = out['ranked'][0]
            self.assertEqual((row['n'], row['authors'], row['confidence'], row['ppm'], row['pph']),
                             (4, 2, 'low', 245, 3600.0))
            self.assertEqual(len(out['works']), 6)
            self.assertEqual(set(out['gallery']), {'carol_20261226T150005Z', 'dave_20261226T150006Z'})

            # Only custom samples -> never enter ranked or estimates even with >=5 samples & >=2 authors
            custom_only = [dict(by_sample['carol_20261226T150005Z'], sample=f'c{i}', author=str(i % 2))
                           for i in range(5)]
            with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
                out_custom = report(custom_only, None)
            self.assertEqual(out_custom['ranked'], [])
            self.assertEqual(out_custom['estimates'], [])
            self.assertEqual(len(out_custom['gallery']), 5)

    @patch.dict('ppm.CLIENT_PLANS', {'cli': {'example'}})
    def test_gallery_cannot_raise_confidence(self):
        rows = [dict(s, qualified=True) for s in batch(5, 2)]
        plans = {'test': [dict(P, plan_id='example', plan_name='Example Plan')]}
        with patch('ppm.upstream', return_value=(dict(C, updatedAt='test'), plans, {'test': R})):
            ranked = report(rows, None)['ranked']
            self.assertEqual(len(ranked), 1)
            self.assertEqual(ranked[0]['plan_name'], 'Example Plan')
            self.assertEqual(ranked[0]['confidence'], 'medium')
            rows[0].update(qualified=False)
            out = report(rows, None)
            self.assertEqual(out['estimates'], [])
            self.assertEqual(len(out['ranked']), 1)
            self.assertEqual(out['ranked'][0]['n'], 4)
            self.assertEqual(out['ranked'][0]['confidence'], 'low')
            self.assertEqual(len(out['works']), 5)
            self.assertEqual(out['gallery'], ['0'])

    def test_unsafe_animation(self):
        for fragment in [b'<set/>', b'<animateTransform attributeName="href"/>', b'<foreignObject/>',
                         b'<script/>', b'<g style="display:none"/>']:
            with self.assertRaises(ValueError):
                check_html(HTML.replace(b'</svg>', fragment + b'</svg>'))
