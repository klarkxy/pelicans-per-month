import contextlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / 'scripts', ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from check_submission import VISUAL, merge_recheck, validate
if __package__:
    from .test_ppm import DummySession, HTML, PASS_CHECKS, batch, fake_eval
else:
    from test_ppm import DummySession, HTML, PASS_CHECKS, batch, fake_eval


HTML_ALT = HTML.replace(b'cx="450"', b'cx="455"')


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(unittest.mock.patch.dict(os.environ))
        for var in ('GITHUB_STEP_SUMMARY', 'GITHUB_OUTPUT', 'GITHUB_EVENT_PATH'):
            os.environ.pop(var, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(contextlib.chdir(tmp.name))
        self.git('init', '-q')
        self.git('config', 'user.name', 'test')
        self.git('config', 'user.email', 'test@example.invalid')
        Path('submissions').mkdir()
        Path('submissions/.gitkeep').touch()
        self.base = self.commit()
        self.folder = Path('submissions/alice_20261226T110000Z')
        self.m = dict(
            model='test',
            harness='cli',
            effort='high',
            version='1',
            setup='clean',
            duration_ms=1000,
            usage=dict(input=100, cache_read=0, cache_write=0, output=100),
            spec='v1',
        )
        self.pr = dict(
            base=dict(ref='submissions'),
            user=dict(login='Alice'),
            title='Pelican: test / cli / high',
            body=(
                '- Spec: v1\r\n- Version: 1\n- Setup: clean\n- Duration-ms: 1000\n'
                '- Method: single call, start to end\n- Usage: no caching\n' + VISUAL
            ),
        )

    @staticmethod
    def git(*args):
        return subprocess.check_output(['git', *args], text=True).strip()

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'test')
        return self.git('rev-parse', 'HEAD')

    def add_bird(self, folder=None, html=HTML, meta=None):
        folder = folder or self.folder
        folder.mkdir()
        (folder / 'metadata.json').write_text(json.dumps(meta or self.m), encoding='utf8')
        (folder / 'pelican.html').write_bytes(html)

    def _patch_eval(self, result=None):
        res = result if result is not None else fake_eval('pass')
        return contextlib.ExitStack()

    def validate_mocked(self, pr, base, head, eval_result=None):
        res = eval_result if eval_result is not None else fake_eval('pass')
        with (
            unittest.mock.patch('ppm.BrowserSession', DummySession),
            unittest.mock.patch('ppm.evaluate_bytes', return_value=res),
        ):
            return validate(pr, base, head)

    def test_success_and_edits(self):
        self.add_bird()
        head = self.commit()
        self.folder.rename('outside')
        self.assertIn('passed', self.validate_mocked(self.pr, self.base, head))
        for changes in [
            dict(base=dict(ref='main')),
            dict(title='wrong'),
            dict(user=dict(login='Bob')),
            dict(body=None),
            *[
                dict(body=self.pr['body'].replace(a, b))
                for a, b in [
                    ('1000', '1001'),
                    ('[x]', '[ ]'),
                    ('no caching', '<usage>'),
                    ('Version: 1', 'Version: 2'),
                    ('Setup: clean', 'Setup: custom'),
                    ('Setup: clean', 'Setup: <metadata.json 中的 setup>'),
                    ('- Setup: clean\n', ''),
                    ('v1', 'v2'),
                    ('Method:', 'Other:'),
                ]
            ],
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.validate_mocked({**self.pr, **changes}, self.base, head)

    def test_eval_status_gating_and_summary(self):
        self.add_bird()
        head = self.commit()
        self.folder.rename('outside')

        # 1. 9/9 pass -> accepted with gallery/ranked summary
        s_pass = Path('summary_pass.md')
        with unittest.mock.patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(s_pass)}):
            self.assertEqual(self.validate_mocked(self.pr, self.base, head, fake_eval('pass')), 'Submission passed')
        self.assertIn('9/9 通过（进入图鉴/榜单）', s_pass.read_text(encoding='utf8'))

        # 2. Safe format-valid motion fail -> accepted into archive, clearly reported
        s_fail = Path('summary_fail.md')
        with unittest.mock.patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(s_fail)}):
            self.assertEqual(
                self.validate_mocked(
                    self.pr, self.base, head, fake_eval('fail', failed={'pedaling': '双脚未跟随脚踏'})
                ),
                'Submission passed',
            )
        fail_text = s_fail.read_text(encoding='utf8')
        self.assertIn('8/9 未通过（仅入实验归档，不进图鉴与榜单）', fail_text)
        self.assertIn('pedaling: 双脚未跟随脚踏', fail_text)

        # 3. preflight_only -> MUST BE REJECTED (never merge without full browser verification!)
        with self.assertRaisesRegex(ValueError, '未完成浏览器运动终审'):
            self.validate_mocked(self.pr, self.base, head, fake_eval('preflight_only'))

        # 4. infra_error -> MUST BE REJECTED
        with self.assertRaisesRegex(ValueError, '基础设施错误'):
            self.validate_mocked(self.pr, self.base, head, fake_eval('infra_error'))

    def test_v2_rejected(self):
        self.add_bird(meta={**self.m, 'spec': 'v2'})
        head = self.commit()
        self.folder.rename('outside')
        pr_v2 = {**self.pr, 'body': self.pr['body'].replace('- Spec: v1', '- Spec: v2')}
        with self.assertRaises(ValueError):
            self.validate_mocked(pr_v2, self.base, head)

    def test_body_ergonomics(self):
        self.add_bird()
        head = self.commit()
        self.folder.rename('outside')
        for method_val, usage_val in [
            ('codex < prompt.txt', 'input < 50k, output < 10k'),
            ('codex < prompt.txt', 'input < 50k; output > 10k'),
        ]:
            body_ok = (
                self.pr['body']
                .replace('single call, start to end', method_val)
                .replace('no caching', usage_val)
            )
            with self.subTest(method_val=method_val, usage_val=usage_val):
                self.assertIn('passed', self.validate_mocked({**self.pr, 'body': body_ok}, self.base, head))
        body_upper = self.pr['body'].replace('- [x]', '- [X]')
        self.assertIn('passed', self.validate_mocked({**self.pr, 'body': body_upper}, self.base, head))
        for bad_body in [
            self.pr['body'].replace('single call, start to end', 'cli <placeholder> run'),
            self.pr['body'].replace('single call, start to end', 'cli < placeholder > run'),
            self.pr['body'].replace('no caching', '<...>'),
            self.pr['body'].replace('no caching', '<…>'),
            self.pr['body'].replace('no caching', '<如何拆分缓存和推理 Token>'),
            self.pr['body'] + '\n' + VISUAL.replace('[x]', '[X]'),
        ]:
            with self.subTest(bad_body=bad_body), self.assertRaises(ValueError):
                self.validate_mocked({**self.pr, 'body': bad_body}, self.base, head)

    def test_draft_cli(self):
        template = Path('.github/pull_request_template.md')
        template.parent.mkdir()
        template.write_bytes((ROOT / template).read_bytes())
        self.add_bird()
        script = str(ROOT / 'scripts' / 'check_submission.py')
        env = dict(os.environ, PYTHONUTF8='1', PPM_NO_BROWSER='1')
        draft = subprocess.check_output(
            [sys.executable, script, '--draft', str(self.folder)],
            text=True, encoding='utf8', env=env,
        )
        title, body = draft.split('\n', 1)
        self.assertEqual(title, 'Pelican: test / cli / high')
        self.assertIn('- Spec: v1', body)
        self.assertIn('- Setup: clean', body)

    def test_local_model_submission(self):
        self.add_bird(meta=dict(self.m, model='private/Org/Qwen3:32B'))
        head = self.commit()
        self.folder.rename('outside')
        pr = dict(self.pr, title='Pelican: qwen3:32b / cli / high')
        self.assertIn('passed', self.validate_mocked(pr, self.base, head))

    def test_custom_setup_summary(self):
        template = Path('.github/pull_request_template.md')
        template.parent.mkdir()
        template.write_bytes((ROOT / template).read_bytes())
        base = self.commit()
        self.add_bird(meta={**self.m, 'setup': 'custom'})
        head = self.commit()
        self.folder.rename('outside')
        body = self.pr['body'].replace('- Setup: clean', '- Setup: custom')
        pr_custom = {**self.pr, 'body': body}
        summary = Path('custom_summary.md')
        with unittest.mock.patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(summary)}):
            self.assertIn('passed', self.validate_mocked(pr_custom, base, head, fake_eval('pass')))
        summary_text = summary.read_text(encoding='utf8')
        self.assertIn('9/9 通过（进入默认图鉴，不进正式榜）', summary_text)
        self.assertIn('非纯净环境', summary_text)
        with self.assertRaisesRegex(ValueError, '- Setup: custom'):
            self.validate_mocked({**pr_custom, 'body': self.pr['body']}, base, head)

    def test_invalid_setup_rejected(self):
        self.add_bird(meta={**self.m, 'setup': 'dirty'})
        head = self.commit()
        self.folder.rename('outside')
        pr_dirty = {**self.pr, 'body': self.pr['body'].replace('Setup: clean', 'Setup: dirty')}
        with self.assertRaisesRegex(ValueError, 'setup'):
            self.validate_mocked(pr_dirty, self.base, head)

    def test_validate_from_diverged_main_evaluates_only_new_sample(self):
        self.git('checkout', '-qb', 'submissions')
        self.add_bird(Path('submissions/zed_20261225T120000Z'), html=HTML)
        sub_base = self.commit()
        self.add_bird(html=HTML_ALT)
        pr_ok = self.commit()
        self.git('checkout', '-q', sub_base)
        self.add_bird(html=HTML)
        pr_dup = self.commit()
        self.git('checkout', '-q', self.base)
        Path('README.md').write_text('main diverged\n', encoding='utf8')
        self.commit()

        with (
            unittest.mock.patch('ppm.BrowserSession', DummySession),
            unittest.mock.patch('ppm.evaluate_bytes', return_value=fake_eval('pass')) as mock_eval,
        ):
            self.assertEqual(validate(self.pr, sub_base, pr_ok), 'Submission passed')
        # Only the newly submitted bird is browser-evaluated; historical baseline birds are Layer-A + dedup checked
        self.assertEqual(mock_eval.call_count, 1)
        self.assertEqual(mock_eval.call_args.kwargs['sample_id'], 'alice_20261226T110000Z')

        with self.assertRaisesRegex(ValueError, 'duplicate HTML'):
            self.validate_mocked(self.pr, sub_base, pr_dup)

    def test_repo_pr_and_complete_deletions(self):
        Path('README.md').touch()
        head = self.commit()
        self.assertEqual(validate(dict(title='docs', base=dict(ref='main')), self.base, head), 'Repository PR')
        with self.assertRaises(ValueError):
            validate(self.pr, self.base, head)

        self.add_bird()
        base = self.commit()
        (self.folder / 'metadata.json').unlink()
        (self.folder / 'pelican.html').unlink()
        self.folder.rmdir()
        Path('README.md').write_text('removed invalid entry\n', encoding='utf8')
        head = self.commit()
        self.assertEqual(
            validate(dict(title='Remove invalid submission', base=dict(ref='main')), base, head),
            'Repository PR',
        )
        with self.assertRaises(ValueError):
            validate(dict(title='Pelican: test / cli / high', base=dict(ref='main')), base, head)
        with self.assertRaises(ValueError):
            validate(dict(self.pr, title='Remove invalid submission'), base, head)
        self.git('checkout', '-q', base)
        (self.folder / 'pelican.html').unlink()
        with self.assertRaises(ValueError):
            validate(dict(title='Partial delete', base=dict(ref='main')), base, self.commit())
        self.git('checkout', '-q', base)
        Path('submissions/.gitkeep').unlink()
        with self.assertRaises(ValueError):
            validate(dict(title='Delete gitkeep', base=dict(ref='main')), base, self.commit())

    def test_mixed_two_birds_old_entry_symlink_duplicate(self):
        self.add_bird()
        Path('scripts').mkdir(exist_ok=True)
        Path('scripts/ppm.py').touch()
        with self.assertRaises(ValueError):
            self.validate_mocked(dict(self.pr, title='docs'), self.base, self.commit())

        self.git('checkout', '-q', self.base)
        self.add_bird()
        self.add_bird(Path('submissions/alice_20261226T120000Z'))
        with self.assertRaises(ValueError):
            self.validate_mocked(self.pr, self.base, self.commit())

        self.git('checkout', '-q', self.base)
        self.add_bird()
        base = self.commit()
        (self.folder / 'metadata.json').write_text('{}', encoding='utf8')
        (self.folder / 'pelican.html').unlink()
        with self.assertRaisesRegex(ValueError, '历史'):
            self.validate_mocked(self.pr, base, self.commit())

        self.git('checkout', '-q', self.base)
        self.add_bird()
        rel = f'{self.folder.as_posix()}/pelican.html'
        (self.folder / 'pelican.html').unlink()
        self.git('add', '-A')
        oid = subprocess.check_output(['git', 'hash-object', '-w', '--stdin'], input=b'metadata.json').decode().strip()
        self.git('update-index', '--add', '--cacheinfo', f'120000,{oid},{rel}')
        self.git('commit', '-qm', 'symlink')
        with self.assertRaisesRegex(ValueError, '普通'):
            self.validate_mocked(self.pr, self.base, self.git('rev-parse', 'HEAD'))

        self.git('checkout', '-q', self.base)
        self.add_bird(Path('submissions/zed_20261225T120000Z'))
        dup_base = self.commit()
        self.add_bird()
        dup_head = self.commit()
        self.folder.rename('outside')
        with self.assertRaisesRegex(ValueError, 'duplicate HTML'):
            self.validate_mocked(self.pr, dup_base, dup_head)

    def test_fast_baseline_dedup_skips_parsing_historical_submissions(self):
        self.git('checkout', '-qb', 'submissions')
        for i in range(3):
            self.add_bird(
                Path(f'submissions/zed_20261225T12000{i}Z'),
                html=HTML.replace(b'cx="450"', f'cx="{450 + i}"'.encode()),
            )
        sub_base = self.commit()
        self.add_bird(html=HTML.replace(b'cx="450"', b'cx="499"'))
        pr_ok = self.commit()
        self.git('checkout', '-q', sub_base)
        # Whitespace-padded duplicate of historical HTML must still be caught
        self.add_bird(html=b'\n  ' + HTML.replace(b'cx="450"', b'cx="451"') + b'\n')
        pr_dup = self.commit()

        import ppm
        real_check_html = ppm.check_html
        checked_blobs = []

        def spy_check_html(raw):
            checked_blobs.append(raw)
            return real_check_html(raw)

        with (
            unittest.mock.patch('ppm.check_html', side_effect=spy_check_html),
            unittest.mock.patch('ppm.BrowserSession', DummySession),
            unittest.mock.patch('ppm.evaluate_bytes', return_value=fake_eval('pass')),
        ):
            self.assertEqual(validate(self.pr, sub_base, pr_ok), 'Submission passed')
        # Only the 1 newly submitted HTML was parsed; the 3 historical baseline entries were hashed without XML parsing.
        self.assertEqual(len(checked_blobs), 1)
        self.assertIn(b'cx="499"', checked_blobs[0])

        with self.assertRaisesRegex(ValueError, 'duplicate HTML'):
            self.validate_mocked(self.pr, sub_base, pr_dup)

    def test_merge_recheck_concurrent_pass_and_collisions(self):
        import relay

        self.git('checkout', '-qb', 'submissions')
        self.add_bird(Path('submissions/zed_20261225T120000Z'), html=HTML)
        sub_base = self.commit()

        # PR 1 merges into submissions (advancing submissions from sub_base -> sub_latest)
        html_1 = HTML.replace(b'cx="450"', b'cx="461"')
        html_2 = HTML.replace(b'cx="450"', b'cx="462"')
        html_3 = HTML.replace(b'cx="450"', b'cx="463"')
        self.add_bird(Path('submissions/alice_20261226T110000Z'), html=html_1)
        sub_latest = self.commit()

        # PR 2 was branched from old sub_base with disjoint dir & HTML -> MUST PASS merge_recheck!
        self.git('checkout', '-q', sub_base)
        self.add_bird(Path('submissions/bob_20261226T110500Z'), html=html_2)
        pr2_head = self.commit()
        pr2 = dict(self.pr, user=dict(login='Bob'))
        self.assertEqual(merge_recheck(pr2, sub_base, pr2_head, sub_latest), 'Merge recheck passed')

        # PR 3 collides on dir name with PR 1 -> REJECTED
        self.git('checkout', '-q', sub_base)
        self.add_bird(Path('submissions/alice_20261226T110000Z'), html=html_3)
        pr3_head = self.commit()
        with self.assertRaisesRegex(ValueError, '已存在'):
            merge_recheck(self.pr, sub_base, pr3_head, sub_latest)

        # PR 4 collides on normalized HTML hash with PR 1 -> REJECTED
        self.git('checkout', '-q', sub_base)
        self.add_bird(Path('submissions/carol_20261226T111000Z'), html=b'\r\n' + html_1 + b' \n')
        pr4_head = self.commit()
        with self.assertRaisesRegex(ValueError, 'duplicate HTML'):
            merge_recheck(dict(self.pr, user=dict(login='Carol')), sub_base, pr4_head, sub_latest)

        # PR 5 tampers with non-submission file -> REJECTED
        self.git('checkout', '-q', sub_base)
        self.add_bird(Path('submissions/dave_20261226T111500Z'), html=html_3)
        Path('scripts').mkdir(exist_ok=True)
        Path('scripts/ppm.py').write_text('# tamper\n', encoding='utf8')
        pr5_head = self.commit()
        with self.assertRaisesRegex(ValueError, '仅接受投稿目录'):
            merge_recheck(dict(self.pr, user=dict(login='Dave')), sub_base, pr5_head, sub_latest)

        # Anonymous collision against concurrent named PR 1 (same art after anonymization) -> REJECTED
        owner = {'type': 'User', 'id': 42, 'login': 'Owner'}
        anon_pr = dict(
            user=owner,
            base={'ref': 'submissions', 'repo': {'owner': owner}},
            title=self.pr['title'],
            body=self.pr['body'],
        )
        anon_files = relay.cleaned({'pelican.html': html_1, 'metadata.json': json.dumps(self.m).encode()})
        self.git('checkout', '-q', sub_base)
        anon_dir = Path('submissions/anon--0123456789abcdef_20261226T112000Z')
        anon_dir.mkdir()
        (anon_dir / 'pelican.html').write_bytes(anon_files['pelican.html'])
        (anon_dir / 'metadata.json').write_bytes(anon_files['metadata.json'])
        anon_head = self.commit()
        with self.assertRaisesRegex(ValueError, 'duplicate HTML'):
            merge_recheck(anon_pr, sub_base, anon_head, sub_latest)

        # Reverse order: latest submissions has anonymous entry, concurrent named PR submits raw with comment -> REJECTED
        self.git('checkout', '-q', sub_latest)
        anon_dir2 = Path('submissions/anon--fedcba9876543210_20261226T112500Z')
        anon_files2 = relay.cleaned({'pelican.html': html_3, 'metadata.json': json.dumps(self.m).encode()})
        anon_dir2.mkdir()
        (anon_dir2 / 'pelican.html').write_bytes(anon_files2['pelican.html'])
        (anon_dir2 / 'metadata.json').write_bytes(anon_files2['metadata.json'])
        sub_with_anon = self.commit()

        self.git('checkout', '-q', sub_base)
        commented_html_3 = html_3.replace(b'<svg ', b'<!-- author note --><svg ')
        self.add_bird(Path('submissions/erin_20261226T113000Z'), html=commented_html_3)
        erin_head = self.commit()
        with self.assertRaisesRegex(ValueError, 'duplicate HTML after anonymization'):
            merge_recheck(dict(self.pr, user=dict(login='Erin')), sub_base, erin_head, sub_with_anon)

        # Unrelated orphan history -> REJECTED
        self.git('checkout', '--orphan', 'orphan-branch')
        self.git('rm', '-rfq', '.')
        Path('submissions').mkdir(exist_ok=True)
        self.add_bird(Path('submissions/frank_20261226T113500Z'), html=html_3)
        orphan_head = self.commit()
        with self.assertRaisesRegex(ValueError, '共同提交历史'):
            merge_recheck(dict(self.pr, user=dict(login='Frank')), sub_base, orphan_head, sub_latest)

        # CLI --merge-recheck end-to-end check
        self.git('checkout', '-q', sub_latest)
        self.git('update-ref', 'refs/remotes/origin/submissions', sub_latest)
        self.git('fetch', '--no-tags', '.', pr2_head)
        event_path = Path('event.json')
        event_path.write_text(json.dumps({
            'pull_request': {
                **pr2,
                'base': {'ref': 'submissions', 'sha': sub_base},
                'head': {'sha': pr2_head},
            },
        }), encoding='utf8')
        env = dict(os.environ, PYTHONUTF8='1', GITHUB_EVENT_PATH=str(event_path))
        out = subprocess.check_output(
            [sys.executable, str(ROOT / 'scripts' / 'check_submission.py'), '--merge-recheck'],
            text=True, encoding='utf8', env=env,
        )
        self.assertIn('Merge recheck passed', out)

    def test_batch_submission_2_to_10_and_draft_cli(self):
        def make_batch_body(names, *, count=None, method='clean cli run', usage='parsed usage', checked=True, relay_line=False):
            lines = [
                '- Spec: v1',
                f'- Count: {len(names) if count is None else count}',
                f"- Submissions: {', '.join(names)}",
                f'- Method: {method}',
                f'- Usage: {usage}',
                f'- [{"x" if checked else " "}] Original work: no copied answer or fabricated usage',
            ]
            if relay_line:
                lines.append('- [x] Anonymous relay: author consent and public files reviewed')
            return '\n'.join(lines)

        # 1. Batch of 2 passes with 1 shared BrowserSession & writes batch summary
        names2 = ['alice_20261226T110001Z', 'alice_20261226T110002Z']
        for i, name in enumerate(names2):
            self.add_bird(Path('submissions') / name, html=HTML.replace(b'cx="450"', f'cx="{451 + i}"'.encode()))
        head2 = self.commit()
        pr2 = dict(
            base=dict(ref='submissions'),
            user=dict(login='Alice'),
            title='Pelican Batch (2): test / cli',
            body=make_batch_body(names2),
        )
        summary_file = Path('batch_summary.md')
        DummySession.enters = 0
        with (
            unittest.mock.patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(summary_file)}),
            unittest.mock.patch('ppm.BrowserSession', DummySession),
            unittest.mock.patch('ppm.evaluate_bytes', return_value=fake_eval('pass')) as mock_eval,
        ):
            self.assertEqual(validate(pr2, self.base, head2), 'Submission passed')
        self.assertEqual(DummySession.enters, 1)
        self.assertEqual(mock_eval.call_count, 2)
        summary_text = summary_file.read_text(encoding='utf8')
        summary_file.unlink()
        self.assertIn('v1 批量投稿（2 只鹈鹕）', summary_text)
        self.assertIn(names2[0], summary_text)
        self.assertIn(names2[1], summary_text)

        # --draft CLI with 2 dirs produces matching title and body template
        draft_out = subprocess.check_output(
            [sys.executable, str(ROOT / 'scripts' / 'check_submission.py'), '--draft',
             f'submissions/{names2[1]}', f'submissions/{names2[0]}'],
            text=True, encoding='utf8', env=dict(os.environ, PYTHONUTF8='1'),
        )
        draft_title, draft_body = draft_out.split('\n', 1)
        self.assertEqual(draft_title, 'Pelican Batch (2): test / cli')
        self.assertIn('- Count: 2', draft_body)
        self.assertIn(f"- Submissions: {', '.join(sorted(names2))}", draft_body)
        filled_body = (
            draft_body
            .replace('<实际客户端调用方式和计时起止点>', 'clean cli run')
            .replace('<如何拆分缓存和推理 Token>', 'parsed usage')
            .replace('- [ ] ', '- [x] ')
        )
        self.assertEqual(
            self.validate_mocked({**pr2, 'title': draft_title, 'body': filled_body}, self.base, head2),
            'Submission passed',
        )

        # Invalid batch title/body mutations rejected
        for bad_pr in [
            {**pr2, 'title': 'Pelican: test / cli / high'},
            {**pr2, 'title': 'Pelican Batch (3): test / cli'},
            {**pr2, 'title': 'Pelican Batch (2):   '},
            {**pr2, 'title': 'Pelican Batch (2): <summary>'},
            {**pr2, 'body': make_batch_body(names2, count=3)},
            {**pr2, 'body': make_batch_body([names2[0]])},
            {**pr2, 'body': make_batch_body([names2[0], names2[0]])},
            {**pr2, 'body': make_batch_body(names2, method='<placeholder>')},
            {**pr2, 'body': make_batch_body(names2, checked=False)},
        ]:
            with self.subTest(bad_pr=bad_pr), self.assertRaises(ValueError):
                self.validate_mocked(bad_pr, self.base, head2)

        # One preflight_only in batch -> REJECTED
        with (
            unittest.mock.patch('ppm.BrowserSession', DummySession),
            unittest.mock.patch('ppm.evaluate_bytes', side_effect=[fake_eval('pass'), fake_eval('preflight_only')]),
            self.assertRaisesRegex(ValueError, '未完成浏览器运动终审'),
        ):
            validate(pr2, self.base, head2)

        # 2. Batch of 10 passes
        self.git('checkout', '-q', self.base)
        names10 = [f'alice_20261226T1200{i:02d}Z' for i in range(10)]
        for i, name in enumerate(names10):
            self.add_bird(Path('submissions') / name, html=HTML.replace(b'cx="450"', f'cx="{460 + i}"'.encode()))
        head10 = self.commit()
        pr10 = dict(
            base=dict(ref='submissions'),
            user=dict(login='Alice'),
            title='Pelican Batch (10): test / cli',
            body=make_batch_body(names10),
        )
        self.assertEqual(self.validate_mocked(pr10, self.base, head10), 'Submission passed')

        # 3. Batch of 11 -> REJECTED (> MAX_BATCH)
        self.add_bird(Path('submissions/alice_20261226T120010Z'), html=HTML.replace(b'cx="450"', b'cx="499"'))
        head11 = self.commit()
        pr11 = dict(
            base=dict(ref='submissions'),
            user=dict(login='Alice'),
            title='Pelican Batch (11): test / cli',
            body=make_batch_body(names10 + ['alice_20261226T120010Z']),
        )
        with self.assertRaisesRegex(ValueError, '最多批量提交 10 只'):
            self.validate_mocked(pr11, self.base, head11)

        # 4. Batch with intra-PR duplicate HTML -> REJECTED
        self.git('checkout', '-q', self.base)
        self.add_bird(Path('submissions') / names2[0], html=HTML)
        self.add_bird(Path('submissions') / names2[1], html=HTML)
        head_dup = self.commit()
        with self.assertRaisesRegex(ValueError, 'duplicate HTML'):
            self.validate_mocked(pr2, self.base, head_dup)

        # 5. Batch with partial directory (missing pelican.html) -> REJECTED
        self.git('checkout', '-q', self.base)
        self.add_bird(Path('submissions') / names2[0], html=HTML)
        partial = Path('submissions') / names2[1]
        partial.mkdir()
        (partial / 'metadata.json').write_text(json.dumps(self.m), encoding='utf8')
        head_partial = self.commit()
        with self.assertRaisesRegex(ValueError, '同时包含'):
            self.validate_mocked(pr2, self.base, head_partial)

        # 6. Batch mixing anonymous and named submissions -> REJECTED
        import relay
        owner = {'type': 'User', 'id': 7, 'login': 'alice'}
        self.git('checkout', '-q', self.base)
        self.add_bird(Path('submissions') / names2[0], html=HTML)
        anon_name = 'anon--0123456789abcdef_20261226T110002Z'
        anon_files = relay.cleaned({'pelican.html': HTML_ALT, 'metadata.json': json.dumps(self.m).encode()})
        anon_dir = Path('submissions') / anon_name
        anon_dir.mkdir()
        (anon_dir / 'pelican.html').write_bytes(anon_files['pelican.html'])
        (anon_dir / 'metadata.json').write_bytes(anon_files['metadata.json'])
        head_mixed = self.commit()
        pr_mixed = dict(
            base={'ref': 'submissions', 'repo': {'owner': owner}},
            user=owner,
            title='Pelican Batch (2): mixed',
            body=make_batch_body([names2[0], anon_name], relay_line=True),
        )
        with self.assertRaisesRegex(ValueError, '混投'):
            self.validate_mocked(pr_mixed, self.base, head_mixed)

        # 7. Pure anonymous batch by owner passes with RELAY line and fails without it
        self.git('checkout', '-q', self.base)
        anon_names = [
            'anon--0123456789abcdef_20261226T110001Z',
            'anon--fedcba9876543210_20261226T110002Z',
        ]
        for idx, aname in enumerate(anon_names):
            afiles = relay.cleaned({
                'pelican.html': HTML.replace(b'cx="450"', f'cx="{470 + idx}"'.encode()),
                'metadata.json': json.dumps(self.m).encode(),
            })
            adir = Path('submissions') / aname
            adir.mkdir()
            (adir / 'pelican.html').write_bytes(afiles['pelican.html'])
            (adir / 'metadata.json').write_bytes(afiles['metadata.json'])
        head_anon_batch = self.commit()
        pr_anon_batch = dict(
            base={'ref': 'submissions', 'repo': {'owner': owner}},
            user=owner,
            title='Pelican Batch (2): anonymous relay',
            body=make_batch_body(anon_names, relay_line=True),
        )
        self.assertEqual(self.validate_mocked(pr_anon_batch, self.base, head_anon_batch), 'Submission passed')
        with self.assertRaisesRegex(ValueError, '匿名代投'):
            self.validate_mocked(
                {**pr_anon_batch, 'body': make_batch_body(anon_names, relay_line=False)},
                self.base,
                head_anon_batch,
            )

        # 8. --draft for pure anonymous batch includes RELAY checkbox, and rejects mixed authors or mixed anon+named
        anon_draft = subprocess.check_output(
            [sys.executable, str(ROOT / 'scripts' / 'check_submission.py'), '--draft',
             f'submissions/{anon_names[0]}', f'submissions/{anon_names[1]}'],
            text=True, encoding='utf8', env=dict(os.environ, PYTHONUTF8='1'),
        )
        self.assertIn('- [ ] Anonymous relay: author consent and public files reviewed', anon_draft)
        self.add_bird(Path('submissions/alice_20261226T110001Z'), html=HTML)
        self.add_bird(Path('submissions/bob_20261226T110002Z'), html=HTML_ALT)
        for bad_pair in (
            ['submissions/alice_20261226T110001Z', 'submissions/bob_20261226T110002Z'],
            ['submissions/alice_20261226T110001Z', f'submissions/{anon_names[0]}'],
        ):
            proc = subprocess.run(
                [sys.executable, str(ROOT / 'scripts' / 'check_submission.py'), '--draft', *bad_pair],
                capture_output=True, text=True, encoding='utf8', env=dict(os.environ, PYTHONUTF8='1'),
            )
            self.assertNotEqual(proc.returncode, 0)
