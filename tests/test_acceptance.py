"""Unit and live-Chromium calibration tests for PPM v1 Layer B (`render_probe.py` + `acceptance.py`)."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / 'scripts', ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
from PIL import Image

import acceptance
import render_probe
from acceptance import (
    GATES,
    PROFILE_KEYS,
    BrowserSession,
    EvaluationResult,
    check_browser_runtime,
    evaluate,
    evaluate_bytes,
    render_previews,
)
from render_probe import (
    ProbeInfraError,
    build_breakpoint_pairs,
    extract_subcycle_resets,
)
from svg_v1 import ROLE_IDS, SVG, PreflightResult, sanitize_and_preflight

FIXTURES_DIR = ROOT / 'fixtures' / 'v1'

POSITIVE_FIXTURES: tuple[str, ...] = (
    'pos_stroke_legs.html',
    'pos_fill_nested_feet.html',
    'pos_brief_occlusion.html',
    'pos_spline_easing.html',
    'pos_translating_wheel.html',
    'pos_cross_seam_catch.html',
)

NEGATIVE_EXPECTED_GATES: dict[str, str] = {
    'neg_same_color_camo.html': 'visibility',
    'neg_always_occluded_leg.html': 'visibility',
    'neg_stub_bill.html': 'bird_beak',
    'neg_symmetric_wheel_no_phase.html': 'wheel_road',
    'neg_reversed_ground.html': 'wheel_road',
    'neg_plain_line_ground.html': 'wheel_road',
    'neg_hairline_bridge.html': 'pedaling',
    'neg_giant_blob.html': 'pedaling',
    'neg_detached_foot.html': 'pedaling',
    'neg_static_wings_dot.html': 'wings',
    'neg_serial_one_ball.html': 'juggling',
    'neg_teleport_jump.html': 'loop',
    'neg_subcycle_reset_jump.html': 'loop',
}


class GeometryAndSignalTests(unittest.TestCase):
    """Fast pure-numpy / pure-Python unit tests for Layer B geometry & signal primitives."""

    def test_connected_components_separates_detached_dot(self):
        mask = np.zeros((100, 120), dtype=bool)
        mask[20:40, 10:50] = True   # attached wing body (800 px)
        mask[25:33, 70:78] = True   # detached orbiting dot (64 px)
        labels, areas = acceptance._connected_components(mask)
        self.assertEqual(len(areas), 2)
        self.assertEqual(sorted(areas.values()), [64, 800])
        self.assertNotEqual(int(labels[30, 25]), int(labels[28, 74]))

    def test_fit_circle_gn_ring_vs_solid_disc(self):
        h, w = 450, 600
        yy, xx = np.mgrid[0:h, 0:w]
        cx, cy, R = 300.0, 345.0, 60.0  # half-res => canvas (600, 690, R=120)
        dist = np.hypot(xx + 0.5 - cx, yy + 0.5 - cy)
        ring = np.abs(dist - R) <= 2.5
        fit = acceptance._fit_circle_gn(ring, scale=0.5)
        self.assertIsNotNone(fit)
        assert fit is not None
        self.assertAlmostEqual(fit['cx'], 600.0, delta=1.5)
        self.assertAlmostEqual(fit['cy'], 690.0, delta=1.5)
        self.assertAlmostEqual(fit['R'], 120.0, delta=1.5)
        self.assertGreaterEqual(fit['ang_covered'], 35.0)
        self.assertLess(fit['inner_frac'], 0.01)

        disc = dist <= R
        fit_disc = acceptance._fit_circle_gn(disc, scale=0.5)
        self.assertIsNotNone(fit_disc)
        assert fit_disc is not None
        self.assertGreater(fit_disc['inner_frac'], 0.08)
        self.assertGreater(fit_disc['rms_r'] / fit_disc['R'], 0.25)

    def test_wheel_delta_deg_sign_and_symmetry(self):
        n_r, n_theta = 24, 360
        thetas = np.arange(n_theta, dtype=np.float64)

        def make_spokes(offset_deg: float, n_spokes: int) -> np.ndarray:
            strip = np.zeros((n_r, n_theta, 4), dtype=np.float64)
            for k in range(n_spokes):
                ang = (offset_deg + k * (360.0 / n_spokes)) % 360.0
                d = np.abs(((thetas - ang + 180.0) % 360.0) - 180.0)
                spoke = d <= 3.0
                strip[:, spoke, :] = 255.0
            return strip

        # Clockwise +15 deg rotation in SVG (+y down) must return positive +15.0 deg.
        s0 = make_spokes(0.0, 6)
        s1 = make_spokes(15.0, 6)
        c_rms, sym = acceptance._wheel_angular_metrics(s0)
        self.assertGreater(c_rms, 30.0)
        self.assertEqual(sym, 6)
        ddeg, pk, sh = acceptance._wheel_delta_deg(s0, s1, max_search_deg=28.0)
        self.assertAlmostEqual(ddeg, 15.0, delta=0.6)
        self.assertGreater(pk, 0.95)
        self.assertGreater(sh, 0.50)

        # Counterclockwise -12 deg must return negative -12.0 deg.
        s_ccw = make_spokes(-12.0, 6)
        ddeg_ccw, _, _ = acceptance._wheel_delta_deg(s0, s_ccw, max_search_deg=28.0)
        self.assertAlmostEqual(ddeg_ccw, -12.0, delta=0.6)

        # Featureless uniform disc must have ~0 angular contrast.
        uniform = np.full((n_r, n_theta, 4), 200.0, dtype=np.float64)
        c_flat, sym_flat = acceptance._wheel_angular_metrics(uniform)
        self.assertLess(c_flat, 1e-3)
        self.assertGreaterEqual(sym_flat, 36)

    def test_ground_horizontal_shift_left_right_and_plain_line(self):
        h, w = 450, 600

        def make_dashed_road(shift_px: int) -> np.ndarray:
            rgba = np.zeros((h, w, 4), dtype=np.uint8)
            # Solid asphalt slab
            rgba[400:440, :, :3] = 80
            rgba[400:440, :, 3] = 255
            # Bright white dashes every 40 half-res px
            for x in range(-80, w + 80, 40):
                xa = max(0, x + shift_px)
                xb = min(w, x + shift_px + 14)
                if xb > xa:
                    rgba[415:422, xa:xb, :3] = 245
            return rgba

        g0 = make_dashed_road(0)
        g_left = make_dashed_road(-9)    # -18 canvas px (leftward)
        g_right = make_dashed_road(+9)   # +18 canvas px (rightward)
        dx_l, pk_l, tex_l = acceptance._ground_horizontal_shift(g0, g_left, scale=0.5)
        dx_r, pk_r, _ = acceptance._ground_horizontal_shift(g0, g_right, scale=0.5)
        self.assertIsNotNone(dx_l)
        self.assertIsNotNone(dx_r)
        self.assertAlmostEqual(dx_l, -18.0, delta=0.5)
        self.assertAlmostEqual(dx_r, +18.0, delta=0.5)
        self.assertGreater(pk_l, 0.95)
        self.assertGreater(pk_r, 0.95)
        self.assertGreater(tex_l, 20.0)

        # Plain featureless horizontal line has zero horizontal texture energy.
        plain = np.zeros((h, w, 4), dtype=np.uint8)
        plain[405:410, :, :3] = 40
        plain[405:410, :, 3] = 255
        dx_p, _, tex_p = acceptance._ground_horizontal_shift(plain, plain, scale=0.5)
        self.assertIsNone(dx_p)
        self.assertLess(tex_p, 1.0)

    def test_extract_subcycle_resets_and_breakpoint_pairs(self):
        svg = ET.fromstring(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 900" width="1200" height="900">'
            '<g id="a"><animateTransform attributeName="transform" type="translate" '
            'values="0 0;10 0" dur="2s" repeatCount="indefinite"/></g>'
            '<g id="b"><animateTransform attributeName="transform" type="translate" '
            'values="0 0;10 0" begin="-500ms" dur="2s" repeatCount="indefinite"/></g>'
            '<g id="c"><animateTransform attributeName="transform" type="translate" '
            'values="0 0;10 0" begin="-0.25" dur="3s" repeatCount="indefinite"/></g>'
            '</svg>'
        )
        resets = extract_subcycle_resets(svg)
        self.assertEqual(resets, [1500, 2000, 2750, 3500, 4000, 5500, 5750])
        pf = PreflightResult(
            ok=True,
            error=None,
            svg_root=svg,
            canonical_svg_bytes=b'<svg/>',
            instrumented_svg_bytes=b'<svg/>',
            role_leaf_map={r: [] for r in ROLE_IDS},
            breakpoint_times_ms=[0, 1500, 2000, 2750, 3500, 4000, 5500, 5750, 6000],
            stats={},
        )
        r_out, pairs = build_breakpoint_pairs(pf)
        self.assertEqual(r_out, [1500, 2000, 2750, 3500, 4000, 5500, 5750])
        self.assertIn((1995, 2005), pairs)
        self.assertIn((2745, 2755), pairs)
        self.assertIn((3995, 4005), pairs)

    def test_save_previews_rejects_path_traversal_sample_id(self):
        frames = [np.zeros((16, 16, 3), dtype=np.uint8) for _ in range(6)]
        with TemporaryDirectory() as tmp:
            for bad in ('../escape', 'sub/name', 'sub\\name', '..', '.hidden', ''):
                with self.assertRaises(ValueError):
                    render_probe.save_previews_from_frames(frames, tmp, bad)
            ok_paths = render_probe.save_previews_from_frames(frames, tmp, 'alice_20261227T100000Z')
            self.assertEqual(set(ok_paths.keys()), {'strip'})
            self.assertTrue(ok_paths['strip'].is_file())
            self.assertEqual(list(Path(tmp).glob('*.webp')), [])

    def test_save_previews_strip_uses_non_harmonic_24frame_phases(self):
        expected_indices = [0, 2, 5, 9, 14, 19]
        self.assertEqual(render_probe._strip_frame_indices(24), expected_indices)
        expected_times_ms = [render_probe.BASE_TC_TIMES_MS[i] for i in expected_indices]
        self.assertEqual(expected_times_ms, [0, 500, 1250, 2250, 3500, 4750])
        self.assertTrue(any(t % 1000 != 0 for t in expected_times_ms))

        # Non-24 frame counts still produce 6 strictly increasing in-bounds indices.
        for n in (6, 7, 12, 30, 48):
            idxs = render_probe._strip_frame_indices(n)
            self.assertEqual(len(idxs), 6)
            self.assertEqual(idxs, sorted(set(idxs)))
            self.assertGreaterEqual(idxs[0], 0)
            self.assertLess(idxs[-1], n)

        # Render 24 distinct solid-color frames and verify each strip tile picks the exact non-harmonic frame.
        colors = [(i * 10, 255 - i * 10, (i * 37) % 256) for i in range(24)]
        frames = [np.full((30, 40, 3), col, dtype=np.uint8) for col in colors]
        with TemporaryDirectory() as tmp:
            written = render_probe.save_previews_from_frames(frames, tmp, 'phase_test_20261227T100000Z')
            self.assertEqual(set(written.keys()), {'strip'})
            self.assertEqual(list(Path(tmp).glob('*.webp')), [])
            with Image.open(written['strip']) as im:
                self.assertEqual(im.size, (1204, 602))
                arr = np.asarray(im.convert('RGB'))
                for pos, frame_idx in enumerate(expected_indices):
                    row, col = divmod(pos, 3)
                    cx = col * 402 + 200
                    cy = row * 302 + 150
                    self.assertEqual(tuple(int(v) for v in arr[cy, cx]), colors[frame_idx])

    def test_eval_pedals_missing_frame_preserves_phase_timestamps(self):
        # 16 iso frames at 375ms intervals, wheel turning 2 full clockwise revs/6s (120 deg/s).
        ts = list(render_probe.ISO_16_TIMES_MS)
        h, w = 450, 600
        cx, cy, R, r_crank = 600.0, 690.0, 110.0, 50.0
        omega = 2.0 * math.pi / 3.0  # 2 turns / 6s
        masks_l = np.zeros((len(ts), h, w), dtype=bool)
        masks_r = np.zeros((len(ts), h, w), dtype=bool)
        yy, xx = np.mgrid[0:h, 0:w]
        for i, t_ms in enumerate(ts):
            if i in (4, 11):  # Drop 2 non-consecutive frames (12.5% missing < 20% limit)
                continue
            theta = omega * (t_ms / 1000.0)
            for masks, off in ((masks_l, math.pi), (masks_r, 0.0)):
                px = (cx + r_crank * math.cos(theta + off)) * 0.5
                py = (cy + r_crank * math.sin(theta + off)) * 0.5
                masks[i] = ((xx + 0.5 - px) ** 2 + (yy + 0.5 - py) ** 2) <= 16.0
        probe = render_probe.ProbeData(
            scale=0.5,
            width=w,
            height=h,
            ch1_times_ms=[],
            ch1_uniform_indices=[],
            ch1_seam_indices={},
            breakpoint_pairs_ms=[],
            reset_times_ms=[],
            ch1_labels=np.zeros((1, 1, 1), dtype=np.uint8),
            iso_times_24_ms=ts,
            iso_times_12_ms=[],
            iso_masks_24={'pedal-left': masks_l, 'pedal-right': masks_r},
            iso_masks_12={},
        )
        wheel_state = {
            'R': R,
            'rim_ts': ts,
            'rim_cx': [cx] * len(ts),
            'rim_cy': [cy] * len(ts),
            'theta_total_rad': 4.0 * math.pi,
            'omega_ts': ts,
            'omega_rad_s': [omega] * len(ts),
        }
        err, _ = acceptance._eval_pedals(probe, wheel_state)
        self.assertIsNone(err)

    def test_contract_constants_and_no_v2_wording(self):
        self.assertEqual(len(GATES), 9)
        self.assertEqual(
            GATES,
            ('structure', 'visibility', 'bird_beak', 'wheel_road', 'pedals', 'pedaling', 'wings', 'juggling', 'loop'),
        )
        self.assertEqual(len(PROFILE_KEYS), 8)
        for fname in ('render_probe.py', 'acceptance.py'):
            src = (ROOT / 'scripts' / fname).read_text(encoding='utf-8')
            self.assertIsNone(
                re.search(r'(?<![a-z0-9_])v2(?![a-z0-9_])', src, re.IGNORECASE),
                f'Found forbidden v2 wording in {fname}',
            )


class CLIRuntimeAndErrorTests(unittest.TestCase):
    """CLI exit codes (0/1/2/3), --preflight-only, --json, and infra error handling."""

    def _sample_valid_bytes(self) -> bytes:
        p = FIXTURES_DIR / POSITIVE_FIXTURES[0]
        if p.exists():
            return p.read_bytes()
        self.skipTest(f'Fixture {p} not present yet')

    def test_preflight_only_flag_and_no_browser_env(self):
        raw = self._sample_valid_bytes()
        with TemporaryDirectory() as tmp:
            fp = Path(tmp) / 'pelican.html'
            fp.write_bytes(raw)

            # 1) --preflight-only exits 0 with explicit notice (not full verification)
            proc = subprocess.run(
                [sys.executable, str(ROOT / 'scripts' / 'acceptance.py'), str(fp), '--preflight-only'],
                capture_output=True,
                text=True,
                encoding='utf-8',
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn('仅预检通过（未做浏览器运动验收）', proc.stdout)

            # 2) Default mode with PPM_NO_BROWSER=1 exits 2 (NEVER fake green!)
            env = dict(os.environ, PPM_NO_BROWSER='1')
            proc2 = subprocess.run(
                [sys.executable, str(ROOT / 'scripts' / 'acceptance.py'), str(fp)],
                capture_output=True,
                text=True,
                encoding='utf-8',
                env=env,
            )
            self.assertEqual(proc2.returncode, 2, proc2.stdout + proc2.stderr)
            self.assertIn('预检通过，运动未验证（未终审）', proc2.stdout)

            # 3) --json with PPM_NO_BROWSER=1 returns structured preflight_only JSON with None profile metrics
            proc3 = subprocess.run(
                [sys.executable, str(ROOT / 'scripts' / 'acceptance.py'), str(fp), '--json'],
                capture_output=True,
                text=True,
                encoding='utf-8',
                env=env,
            )
            self.assertEqual(proc3.returncode, 2, proc3.stdout + proc3.stderr)
            data = json.loads(proc3.stdout)
            self.assertEqual(data['status'], 'preflight_only')
            self.assertEqual(data['exit_code'], 2)
            self.assertIsNone(data['checks']['structure'])
            for g in GATES[1:]:
                self.assertIsNotNone(data['checks'][g])
            for k in PROFILE_KEYS:
                if k != 'eval_ms':
                    self.assertIsNone(data['profile'][k])

    def test_structure_failure_marks_all_9_gates_non_pass(self):
        bad = b'<!doctype html><html><body style="margin:0"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 900" width="1200" height="900"><script>alert(1)</script></svg></body></html>'
        res = evaluate_bytes(bad, browser=False)
        self.assertIsInstance(res, EvaluationResult)
        self.assertEqual(res.status, 'fail')
        self.assertEqual(res['exit_code'], 1)
        self.assertFalse(res.passed)
        for g in GATES:
            self.assertIsNotNone(res.checks[g], f'Gate {g} must not be None when structure fails')

    def test_infra_error_returns_exit_3(self):
        raw = self._sample_valid_bytes()
        with patch('acceptance.check_browser_runtime', return_value=(True, None)), \
             patch.object(BrowserSession, 'probe_document', side_effect=ProbeInfraError('simulated crash')):
            res = evaluate_bytes(raw, browser=True)
        self.assertEqual(res.status, 'infra_error')
        self.assertEqual(res.exit_code, 3)
        self.assertIsNone(res.checks['structure'])
        for g in GATES[1:]:
            self.assertIsNotNone(res.checks[g])

    def test_flat_sandbox_copy_runs_preflight_only(self):
        raw = self._sample_valid_bytes()
        sandbox_sources = (
            ROOT / 'docs' / 'prompt.txt',
            ROOT / 'docs' / 'TASK.md',
            ROOT / 'scripts' / 'svg_v1.py',
            ROOT / 'scripts' / 'render_probe.py',
            ROOT / 'scripts' / 'acceptance.py',
            ROOT / 'scripts' / 'ppm.py',
        )
        with TemporaryDirectory() as tmp:
            sandbox = Path(tmp) / 'sandbox'
            sandbox.mkdir()
            for src in sandbox_sources:
                self.assertTrue(src.is_file(), f'Missing sandbox source file: {src}')
                shutil.copy2(src, sandbox / src.name)
            # TASK.md travels without the repository's docs/ and scripts/ layout.
            task = (sandbox / 'TASK.md').read_text(encoding='utf8')
            for link in re.findall(r'\]\(([^)]+)\)', task):
                path = link.partition('#')[0]
                if path and '://' not in path:
                    self.assertTrue((sandbox / path).is_file(), f'Broken sandbox link: {link}')
            (sandbox / 'pelican.html').write_bytes(raw)

            env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
            proc = subprocess.run(
                [sys.executable, 'acceptance.py', 'pelican.html', '--preflight-only'],
                cwd=sandbox,
                capture_output=True,
                text=True,
                encoding='utf-8',
                env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn('仅预检通过（未做浏览器运动验收）', proc.stdout)

            proc_ppm = subprocess.run(
                [sys.executable, '-c', 'import ppm; fp = ppm.engine_fingerprint(); assert len(fp) == 64 and fp == ppm.engine_fingerprint(".")'],
                cwd=sandbox,
                capture_output=True,
                text=True,
                encoding='utf-8',
                env=env,
            )
            self.assertEqual(proc_ppm.returncode, 0, proc_ppm.stdout + proc_ppm.stderr)

            # Even if a flat sandbox happens to be named "scripts" with an unrelated parent requirements.txt,
            # engine_fingerprint() must ignore the parent file and agree with engine_fingerprint('.').
            named_scripts = Path(tmp) / 'scripts'
            named_scripts.mkdir()
            (Path(tmp) / 'requirements.txt').write_text('unrelated==1.0\n', encoding='utf-8')
            for src in sandbox_sources:
                shutil.copy2(src, named_scripts / src.name)
            proc_named = subprocess.run(
                [
                    sys.executable,
                    '-c',
                    'import ppm; a = ppm.engine_fingerprint(); b = ppm.engine_fingerprint("."); assert a == b; print(a)',
                ],
                cwd=named_scripts,
                capture_output=True,
                text=True,
                encoding='utf-8',
                env=env,
            )
            self.assertEqual(proc_named.returncode, 0, proc_named.stdout + proc_named.stderr)
            (Path(tmp) / 'requirements.txt').write_text('unrelated==2.0\n', encoding='utf-8')
            proc_named2 = subprocess.run(
                [sys.executable, '-c', 'import ppm; print(ppm.engine_fingerprint())'],
                cwd=named_scripts,
                capture_output=True,
                text=True,
                encoding='utf-8',
                env=env,
            )
            self.assertEqual(proc_named2.returncode, 0, proc_named2.stdout + proc_named2.stderr)
            self.assertEqual(proc_named.stdout.strip(), proc_named2.stdout.strip())

    def test_cli_missing_file_and_bad_args_no_traceback(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / 'scripts' / 'acceptance.py')],
            capture_output=True,
            text=True,
            encoding='utf-8',
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn('Traceback', proc.stderr)

        proc2 = subprocess.run(
            [sys.executable, str(ROOT / 'scripts' / 'acceptance.py'), str(ROOT / 'does_not_exist_12345.html')],
            capture_output=True,
            text=True,
            encoding='utf-8',
        )
        self.assertEqual(proc2.returncode, 1)
        self.assertNotIn('Traceback', proc2.stderr)


class LiveChromiumCalibrationTests(unittest.TestCase):
    """End-to-end live Chromium calibration against all 6 positive + 13 negative v1 fixtures."""

    session: BrowserSession | None = None

    @classmethod
    def setUpClass(cls) -> None:
        ok, reason = check_browser_runtime()
        if not ok:
            raise unittest.SkipTest(f'Pinned Chromium unavailable: {reason}')
        if not FIXTURES_DIR.is_dir():
            raise unittest.SkipTest(f'Fixtures directory not found: {FIXTURES_DIR}')
        cls.session = BrowserSession()
        cls.session.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.session is not None:
            cls.session.close()
            cls.session = None

    def test_all_6_positive_fixtures_pass_9_of_9(self):
        for fname in POSITIVE_FIXTURES:
            path = FIXTURES_DIR / fname
            with self.subTest(fixture=fname):
                self.assertTrue(path.is_file(), f'Missing positive fixture {path}')
                res = evaluate(path, session=self.session)
                self.assertEqual(res.status, 'pass', f'{fname} failed: {res.checks}')
                self.assertEqual(res.exit_code, 0)
                self.assertTrue(res.passed)
                for g in GATES:
                    self.assertIsNone(res.checks[g], f'{fname} failed gate {g}: {res.checks[g]}')
                # Continuous telemetry must be populated with real physical measurements.
                prof = res.profile
                self.assertIsNotNone(prof['wheel_radius_px'])
                self.assertGreater(prof['wheel_radius_px'], 40.0)
                self.assertIsNotNone(prof['wing_sweep_r'])
                self.assertGreater(prof['wing_sweep_r'], 0.2)
                self.assertIsNotNone(prof['ball_airborne_ratio'])
                self.assertGreater(prof['ball_airborne_ratio'], 0.2)
                self.assertGreaterEqual(prof['max_simultaneous_airborne'], 2)
                self.assertGreater(prof['mean_simultaneous_airborne'], 0.8)
                self.assertIsNotNone(prof['velocity_smoothness_r_per_s'])
                self.assertGreater(prof['eval_ms'], 0)

    def test_all_13_negative_fixtures_fail_exact_gate(self):
        for fname, expected_gate in NEGATIVE_EXPECTED_GATES.items():
            path = FIXTURES_DIR / fname
            with self.subTest(fixture=fname, expected_gate=expected_gate):
                self.assertTrue(path.is_file(), f'Missing negative fixture {path}')
                res = evaluate(path, session=self.session)
                self.assertEqual(res.status, 'fail', f'{fname} unexpectedly passed!')
                self.assertEqual(res.exit_code, 1)
                self.assertIsNone(res.checks['structure'], f'{fname} should pass Layer A: {res.checks["structure"]}')
                self.assertIsNotNone(
                    res.checks[expected_gate],
                    f'{fname} did NOT fail expected gate {expected_gate!r}! Full checks: {res.checks}',
                )

    def test_strip_previews_generated_without_webp(self):
        path = FIXTURES_DIR / POSITIVE_FIXTURES[0]
        raw = path.read_bytes()
        with TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / 'previews'
            res = evaluate_bytes(raw, preview_dir=out_dir, sample_id='sample_a', session=self.session)
            self.assertEqual(res.status, 'pass')
            self.assertEqual(res.previews, {'strip': 'sample_a_strip.png'})
            strip_p = out_dir / 'sample_a_strip.png'
            self.assertTrue(strip_p.is_file())
            self.assertEqual(list(out_dir.glob('*.webp')), [])
            self.assertEqual(list(out_dir.glob('*.svg')), [])
            with Image.open(strip_p) as im:
                self.assertEqual(im.size, (1204, 602))
                arr_a = np.asarray(im.convert('RGB'), dtype=np.float32)

            # Also verify standalone render_previews() using canonical_svg_bytes (2 batched captures)
            assert res.preflight.canonical_svg_bytes is not None
            written = render_previews(
                res.preflight.canonical_svg_bytes,
                out_dir,
                'sample_b',
                session=self.session,
            )
            self.assertEqual(set(written.keys()), {'strip'})
            self.assertTrue(written['strip'].is_file())
            self.assertEqual(list(out_dir.glob('*.webp')), [])
            with Image.open(written['strip']) as im:
                self.assertEqual(im.size, (1204, 602))
                arr_b = np.asarray(im.convert('RGB'), dtype=np.float32)
            # Both paths must capture the same 6 non-harmonic timestamps (0, 0.5, 1.25, 2.25, 3.5, 4.75s)
            self.assertLess(float(np.mean(np.abs(arr_a - arr_b))), 3.0)

    def test_cli_live_pass_and_fail_exit_codes(self):
        pos = FIXTURES_DIR / POSITIVE_FIXTURES[0]
        neg = FIXTURES_DIR / 'neg_reversed_ground.html'
        proc_pos = subprocess.run(
            [sys.executable, str(ROOT / 'scripts' / 'acceptance.py'), str(pos)],
            capture_output=True,
            text=True,
            encoding='utf-8',
        )
        self.assertEqual(proc_pos.returncode, 0, proc_pos.stdout + proc_pos.stderr)
        self.assertIn('9/9', proc_pos.stdout)

        proc_neg = subprocess.run(
            [sys.executable, str(ROOT / 'scripts' / 'acceptance.py'), str(neg), '--json'],
            capture_output=True,
            text=True,
            encoding='utf-8',
        )
        self.assertEqual(proc_neg.returncode, 1, proc_neg.stdout + proc_neg.stderr)
        payload = json.loads(proc_neg.stdout)
        self.assertEqual(payload['status'], 'fail')
        self.assertIsNotNone(payload['checks']['wheel_road'])
        self.assertIsNone(payload['checks']['structure'])


if __name__ == '__main__':
    unittest.main()
