import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.discussion import Discussion
from scripts.discussion_metrics import evaluate, vote
from scripts.install_discussion_skill import install, installation_lock
import scripts.install_discussion_skill as installer


def proposal(answer='answer'):
    return {'answer': answer, 'rationale': 'bounded explanation', 'evidence': ['fixture: fact'], 'uncertainties': []}


class DiscussionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ad-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'board'
        self.d = Discussion(self.root, create=True)
        self.d.start('CASE', 'Choose a design', ['A', 'B'])

    def release(self):
        a = self.d.submit('CASE', 'A', 'proposal', proposal('A'), 'a')
        b = self.d.submit('CASE', 'B', 'proposal', proposal('B'), 'b')
        self.d.advance('CASE', 'proposal')
        return a, b

    def review(self):
        a, b = self.release()
        review = self.d.submit('CASE', 'B', 'review', {'target': a['id'], 'assessment': 'Missing edge case', 'concern': True, 'evidence': ['fixture']}, 'br')
        self.d.submit('CASE', 'A', 'review', {'target': b['id'], 'assessment': 'No issue found', 'concern': False, 'evidence': []}, 'ar')
        self.d.advance('CASE', 'review')
        return review

    def test_independent_barrier_and_retry(self):
        a = self.d.submit('CASE', 'A', 'proposal', proposal(), 'a')
        self.assertEqual(self.d.submit('CASE', 'A', 'proposal', proposal(), 'a')['id'], a['id'])
        with self.assertRaisesRegex(ValueError, 'different content'):
            self.d.submit('CASE', 'A', 'proposal', proposal('changed'), 'a')
        self.assertFalse(any(r['kind'] == 'proposal' for r in self.d.read('CASE', 'B')['records']))
        self.assertFalse(any('PROPOSAL' in self.d.board.read(r['entry'])['text'] for r in self.d.board.list(channel='CASE')))
        with self.assertRaisesRegex(ValueError, 'waiting for B'):
            self.d.advance('CASE', 'proposal')
        self.d.submit('CASE', 'B', 'proposal', proposal('second'), 'b')
        self.d.advance('CASE', 'proposal')
        self.assertEqual(sum(r['kind'] == 'proposal' for r in self.d.read('CASE', 'B')['records']), 2)

    def test_unread_ack_full_body_and_phase_reveal(self):
        first = self.d.read('CASE', 'B', unread=True)['records']
        self.d.acknowledge('CASE', 'B', [r['id'] for r in first])
        self.release()
        self.assertEqual(len(self.d.read('CASE', 'B', unread=True)['records']), 3)
        self.assertEqual(len(self.d.read('CASE', 'B', unread=True)['records']), 3)
        a = self.d.read('CASE', 'A', query='bounded explanation')['records']
        self.assertEqual(len(a), 2)
        for _ in range(3):
            page = self.d.read('CASE', 'B', limit=1, unread=True)
            self.d.acknowledge('CASE', 'B', [page['records'][0]['id']])
        self.assertEqual(self.d.read('CASE', 'B', unread=True)['records'], [])

    def test_all_concerns_accounted_and_independent_verification(self):
        review = self.review(); target = review['id']
        decision = dict(proposal(), resolved=[], unresolved=[]); decision.pop('uncertainties')
        with self.assertRaisesRegex(ValueError, 'every concern'):
            self.d.submit('CASE', 'HOST', 'decision', decision, 'decision')
        decision['resolved'] = [target]
        with self.assertRaisesRegex(ValueError, 'lacks'):
            self.d.submit('CASE', 'HOST', 'decision', decision, 'decision')
        check = {'target': target, 'result': 'supported', 'summary': 'Ran fixture', 'evidence': ['actual fixture result']}
        with self.assertRaisesRegex(ValueError, 'other than'):
            self.d.submit('CASE', 'A', 'verification', check, 'check')
        self.d.submit('CASE', 'HOST', 'verification', check, 'check')
        with self.assertRaisesRegex(ValueError, 'author response'):
            self.d.submit('CASE', 'HOST', 'decision', decision, 'decision')
        self.d.submit('CASE', 'A', 'response', {'target': target, 'answer': 'Addressed the edge case', 'evidence': ['fixture']}, 'response')
        result = self.d.submit('CASE', 'HOST', 'decision', decision, 'decision')
        self.assertEqual(self.d.status('CASE')['phase'], 'closed')
        self.assertEqual(self.d.submit('CASE', 'HOST', 'decision', decision, 'decision')['id'], result['id'])

    def test_unresolved_is_valid_and_conflicting_checks_not_silenced(self):
        target = self.review()['id']
        self.d.submit('CASE', 'A', 'response', {'target': target, 'answer': 'Reviewed evidence', 'evidence': ['fixture']}, 'response')
        for result in ('supported', 'contradicted'):
            self.d.submit('CASE', 'HOST', 'verification', {'target': target, 'result': result, 'summary': result, 'evidence': ['fixture']}, result)
        decision = {'answer': 'Cannot decide yet', 'rationale': 'conflicting evidence', 'evidence': [], 'resolved': [target], 'unresolved': []}
        with self.assertRaisesRegex(ValueError, 'lacks'):
            self.d.submit('CASE', 'HOST', 'decision', decision, 'decision')
        decision['resolved'], decision['unresolved'] = [], [target]
        self.d.submit('CASE', 'HOST', 'decision', decision, 'decision')

    def test_projection_recovers_failure_without_duplicate(self):
        real_post = self.d.board.post
        def crash(*args, **kwargs):
            real_post(*args, **kwargs)
            raise OSError('crash after board write')
        self.d.submit('CASE', 'A', 'proposal', proposal(), 'a')
        self.d.submit('CASE', 'B', 'proposal', proposal(), 'b')
        with patch.object(self.d.board, 'post', side_effect=crash):
            with self.assertRaises(OSError): self.d.advance('CASE', 'proposal')
        self.d.advance('CASE', 'proposal'); self.d.sync('CASE')
        self.assertEqual(len(self.d.board.list(channel='CASE', limit=1000)), 4)

    def test_backlog_over_twenty_and_legacy_body_search(self):
        a, _ = self.release()
        for index in range(30):
            self.d.submit('CASE', 'B', 'review', {'target': a['id'], 'assessment': 'ordinary ' * 40 + 'TAIL-MARKER', 'concern': False, 'evidence': []}, f'br-{index}')
        seen = []
        while True:
            page = self.d.read('CASE', 'A', limit=20, unread=True)
            if not page['records']: break
            ids = [r['id'] for r in page['records']]
            seen.extend(ids)
            self.d.acknowledge('CASE', 'A', ids)
        self.assertEqual(len(seen), 34)
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(len(self.d.read('CASE', 'A', query='TAIL-MARKER', limit=100)['records']), 30)
        self.assertEqual(self.d.board.list(channel='CASE', term='TAIL-MARKER'), [])
        self.assertEqual(len(self.d.board.list(channel='CASE', term='TAIL-MARKER', full_text=True, limit=100)), 30)

    def test_concurrent_processes_same_request(self):
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'discussion.py'
        payload = Path(self.temp.name) / 'proposal.json'; payload.write_text(json.dumps(proposal()))
        args = [sys.executable, str(script), '--root', str(self.root), 'submit', 'CASE', '--agent', 'A', '--kind', 'proposal', '--file', str(payload), '--request-key', 'same']
        processes = [subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(4)]
        results = []
        for process in processes:
            stdout, stderr = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 0, stderr)
            results.append(json.loads(stdout)['id'])
        self.assertEqual(len(set(results)), 1)

    def test_missing_status_does_not_create_storage(self):
        missing = Path(self.temp.name) / 'typo'
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'discussion.py'
        result = subprocess.run([sys.executable, str(script), '--root', str(missing), 'status', 'MISSING'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(missing.exists())

    def test_unknown_nested_payload_rejected_before_commit(self):
        nested = [[] for _ in range(16000)]
        for _ in range(40):
            nested = [nested]
        payload = dict(proposal(), unsupported=nested)
        before = self.d.status('CASE')['records']
        with self.assertRaisesRegex(ValueError, 'documented fields'):
            self.d.submit('CASE', 'A', 'proposal', payload, 'oversized-projection')
        self.assertEqual(self.d.status('CASE')['records'], before)

    def test_malformed_verification_fails_cleanly_without_mutation(self):
        concern = self.review()
        before = self.d.status('CASE')['records']
        payload = {'target': concern['id'], 'result': [], 'summary': 'bad result type', 'evidence': []}
        with self.assertRaisesRegex(ValueError, 'verification result'):
            self.d.submit('CASE', 'HOST', 'verification', payload, 'bad-result')
        self.assertEqual(self.d.status('CASE')['records'], before)

    def test_projection_recovery_beyond_latest_thousand(self):
        a, _ = self.release()
        with self.d.connect() as db:
            db.execute('UPDATE records SET board_entry=NULL WHERE id=?', (a['id'],))
        for index in range(1001):
            self.d.board.post('OTHER', f'Unrelated note {index}', channel='CASE')
        self.d.sync('CASE')
        matches = self.d.board.list(channel='CASE', term=f'[DISCUSSION CASE #{a["id"]}]', limit=1000)
        self.assertEqual(len(matches), 1)

    def test_projection_recovery_checks_body_and_sender(self):
        a, _ = self.release()
        a = self.d.read('CASE', 'A', record_id=a['id'])['records'][0]
        with self.d.connect() as db:
            db.execute('UPDATE records SET board_entry=NULL WHERE id=?', (a['id'],))
        expected = self.d.board.read(a['board_entry'])['text']
        self.d.board.post('OTHER', f'[DISCUSSION CASE #{a["id"]}]\nUnrelated quoted marker', channel='CASE')
        self.d.sync('CASE')
        recovered = self.d.read('CASE', 'A', record_id=a['id'])['records'][0]
        self.assertEqual(self.d.board.read(recovered['board_entry'])['text'], expected)

    def test_prompts_use_relevant_content_without_storage_fields(self):
        concern = self.review()
        text = self.d.prompt('CASE', 'A', 'response', concern['id'])
        packet = json.loads(text.split('BRIEF AND EVIDENCE:\n', 1)[1])
        records = packet['discussion']
        self.assertEqual({r['id'] for r in records}, {concern['id'], concern['payload']['target']})
        self.assertTrue(all(set(r) == {'id', 'author', 'kind', 'payload'} for r in records))
        decision = json.loads(self.d.prompt('CASE', 'HOST', 'decision').split('BRIEF AND EVIDENCE:\n', 1)[1])
        self.assertEqual({r['kind'] for r in decision['discussion']}, {'proposal', 'review'})


class EvaluationTests(unittest.TestCase):
    def test_blank_gold_cannot_be_scored_as_success(self):
        with self.assertRaisesRegex(ValueError, 'gold'):
            evaluate([{'id': 'blank', 'gold': '', 'arms': {'discussion': {'final': ''}}}])
        result = evaluate([{'id': 'unanswered', 'gold': 'A', 'arms': {'discussion': {'final': ''}}}])
        self.assertEqual(result['arms']['discussion']['accuracy'], 0)

    def test_invalid_input_reports_value_error(self):
        for cases in (None, [None], [{'id': 'x', 'arms': {'a': None}}],
                      [{'id': 'x', 'arms': {'a': {'final': 'A', 'usage': None}}}],
                      [{'id': 'x', 'arms': {'a': {'final': 'A', 'usage': {'cost': float('inf')}}}}]):
            with self.subTest(cases=cases), self.assertRaises(ValueError):
                evaluate(cases)

    def test_tie_and_unknown_gold_are_not_success(self):
        self.assertTrue(vote(['A', 'B'])['tied'])
        self.assertEqual(evaluate([{'id': 'unknown', 'arms': {'discussion': {'final': 'A'}}}])['arms']['discussion']['accuracy'], None)

    def test_flip_denominator_and_missing_usage(self):
        result = evaluate([{'id': 'known', 'gold': 'A', 'arms': {'discussion': {
            'final': 'B', 'initial': ['A', 'A', 'B'], 'agent_final': ['B', 'A', 'A']}}}])['arms']['discussion']
        self.assertEqual(result['correct_to_incorrect_rate'], .5)
        self.assertIsNone(result['usage_totals']['cost'])


class InstallationTests(unittest.TestCase):
    def copy_source(self, root):
        source = Path(__file__).resolve().parents[1]
        candidate = root / 'source'
        for directory in ('scripts', 'skills', 'third_party'):
            shutil.copytree(source / directory, candidate / directory, ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('LICENSE', 'requirements-providers.lock'):
            shutil.copy2(source / name, candidate / name)
        return candidate

    def test_interrupted_update_resumes_and_preserves_manifest(self):
        with tempfile.TemporaryDirectory(prefix='ad-update-') as root:
            root = Path(root); target = root / 'agent-discussion'
            install(target)
            candidate = self.copy_source(root)
            updated = candidate / 'scripts' / 'discussion.py'
            updated.write_text(updated.read_text(encoding='utf-8') + '\n# Update fixture\n', encoding='utf-8')
            original_manifest = (target / 'installation.json').read_bytes()
            real_replace = installer.os.replace
            def fail_after_replace(source, destination):
                real_replace(source, destination)
                expected = target / 'scripts' / 'discussion.py'
                if expected.is_file() and Path(destination).samefile(expected):
                    raise OSError('simulated interruption')
            with patch.object(installer.os, 'replace', side_effect=fail_after_replace):
                with self.assertRaises(OSError):
                    install(target, candidate)
            self.assertEqual((target / 'installation.json').read_bytes(), original_manifest)
            install(target, candidate)
            self.assertEqual((target / 'scripts' / 'discussion.py').read_bytes(), updated.read_bytes())
            self.assertNotEqual((target / 'installation.json').read_bytes(), original_manifest)

    def test_partial_first_install_resumes_without_overwriting_unmanaged_files(self):
        with tempfile.TemporaryDirectory(prefix='ad-first-') as root:
            target = Path(root) / 'agent-discussion'
            real_replace = installer.os.replace
            def fail_after_replace(source, destination):
                real_replace(source, destination)
                raise OSError('simulated first-file interruption')
            with patch.object(installer.os, 'replace', side_effect=fail_after_replace):
                with self.assertRaises(OSError):
                    install(target)
            self.assertFalse((target / 'installation.json').exists())
            (target / 'personal-note.txt').write_text('keep me')
            install(target)
            self.assertEqual((target / 'personal-note.txt').read_text(), 'keep me')
            self.assertTrue((target / 'installation.json').is_file())

    def test_parallel_installer_refuses_lock_then_recovers(self):
        with tempfile.TemporaryDirectory(prefix='ad-lock-') as root:
            target = Path(root) / 'agent-discussion'
            script = Path(installer.__file__).resolve()
            with installation_lock(target):
                result = subprocess.run([sys.executable, str(script), '--destination', str(target)], capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 2)
                self.assertIn('another skill installation', result.stderr)
            install(target)

    def test_self_contained_install_and_user_edit_preserved(self):
        with tempfile.TemporaryDirectory(prefix='ad-install-') as root:
            target = Path(root) / 'agent-discussion'
            result = install(target)
            self.assertGreater(result['verified_files'], 10)
            script = target / 'scripts' / 'discussion.py'
            run = subprocess.run([sys.executable, str(script), '--help'], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            install(target)
            skill = target / 'SKILL.md'; skill.write_text(skill.read_text() + '\nUser customization\n')
            with self.assertRaisesRegex(ValueError, 'changed'):
                install(target)
            self.assertIn('User customization', skill.read_text())


if __name__ == '__main__':
    unittest.main()
