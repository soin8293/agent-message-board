import concurrent.futures
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from scripts.board import Board, TYPES, encode, decode, main, new_id, render, write_bytes
from examples.independent_processes import run
from examples.benchmark import benchmark

CLI = str(Path(__file__).resolve().parents[1] / 'scripts' / 'board.py')


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='amb-')
        self.addCleanup(self.temp.cleanup)
        self.b = Board(Path(self.temp.name) / 'b')
        self.b.init()

    def test_initialization(self):
        self.b.init()
        self.assertEqual(self.b.list(), [])
        (self.b.root / 'VERSION').write_text('2\n')
        with self.assertRaises(ValueError): self.b.init()

    def test_join_and_peer_discovery(self):
        fresh = Board(Path(self.temp.name) / 'new')
        note = fresh.join('writer', 'I will write the guide')
        self.assertEqual(fresh.peers(), ['WRITER'])
        self.assertEqual(fresh.read(note['entry'])['text'], 'I will write the guide')
        self.assertEqual(note['type'], 'STATUS')
        fresh.join('reviewer', 'I will check the guide')
        self.assertEqual(fresh.peers(limit=1), ['REVIEWER'])
        fresh.scope(inbox='OLD', create=True)
        (fresh.root / 'inbox' / 'zzINBOX_bad_name').mkdir()
        self.assertEqual(fresh.peers(), ['OLD', 'REVIEWER', 'WRITER'])
        with self.assertRaises(ValueError): fresh.peers(limit=0)

    def test_send_rejects_two_destinations(self):
        with contextlib.redirect_stderr(io.StringIO()):
            code = main(['--root', str(self.b.root), 'send', '--from', 'A', '--to', 'C', 'B', 'hello'])
        self.assertEqual(code, 2)
        self.assertEqual(self.b.list(all_scopes=True), [])

    def test_new_agents_join_together(self):
        root = Path(self.temp.name) / 'fresh'
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            notes = list(pool.map(lambda i: Board(root).join(f'A{i}', 'hello'), range(8)))
        self.assertEqual(len(Board(root).peers()), 8)
        self.assertEqual(len({note['id'] for note in notes}), 8)

    def test_join_waits_for_in_progress_setup(self):
        root = Path(self.temp.name) / 'slow-init'
        opened = threading.Event()
        def slow_write(path, data):
            if path.name == 'VERSION' and not opened.is_set():
                with path.open('xb') as stream:
                    opened.set()
                    time.sleep(0.1)
                    stream.write(data)
            else:
                write_bytes(path, data)
        with patch('scripts.board.write_bytes', side_effect=slow_write):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(Board(root).join, 'A')
                self.assertTrue(opened.wait(2))
                second = pool.submit(Board(root).join, 'B')
                self.assertEqual(first.result(timeout=3)['sender'], 'A')
                self.assertEqual(second.result(timeout=3)['sender'], 'B')

    def test_encoding_roundtrip_and_safe_names(self):
        for text in ['hello world', 'a_b~z', '../CON<>:"/\\|?*.', '你好 🌍 é', '\x00\n\x1b[31m', 'A a']:
            self.assertEqual(decode(encode(text)), text)
            message = self.b.post('a', text)
            self.assertEqual(self.b.read(message['entry'])['text'], text)
            self.assertFalse(any(c in Path(message['entry']).name for c in '<>:"/\\|?*'))

    def test_strict_encoding(self):
        for text in ['~', '~ff', '~GG', 'raw.', '~FF']:
            with self.assertRaises((ValueError, UnicodeError)): decode(text)

    def test_short_message_is_complete_empty_directory(self):
        row = self.b.post('A', 'tests pass')
        self.assertFalse(row['overflow'])
        self.assertEqual(list((self.b.root / row['entry']).iterdir()), [])
        self.assertEqual(self.b.list()[0]['text'], 'tests pass')
        self.assertEqual(self.b.metrics['payload_reads'], 0)

    def test_long_unicode_message(self):
        text = '🌍 findings\r\n' * 2000
        row = self.b.post('A', text)
        self.assertTrue(row['overflow'])
        self.assertLessEqual(len(Path(row['entry']).name), 200)
        self.assertEqual(self.b.read(row['entry'])['text'], text)
        self.assertNotEqual(self.b.list()[0]['text'], text)

    def test_limits(self):
        for text in ['', 'x' * (1024 * 1024 + 1)]:
            with self.assertRaises(ValueError): self.b.post('A', text)
        for value in ['../x', 'a_b', 'a' * 13, 'é', 'ß']:
            with self.assertRaises(ValueError): self.b.post(value, 'x')
        with self.assertRaises(ValueError): self.b.list(limit=0)
        with self.assertRaises(ValueError): self.b.post('A', 'x', kind='BOGUS')

    def test_long_root_fails_actionably(self):
        deep = Board(self.b.root / ('x' * (180 - len(str(self.b.root)) - 1)))
        deep.init()
        with self.assertRaisesRegex(ValueError, 'shorter'): deep.post('A', 'hello')

    def test_malformed_and_partial_entries(self):
        (self.b.root / 'board' / 'zzBROKEN').mkdir()
        row = self.b.post('A', 'x' * 1000)
        (self.b.root / row['entry'] / 'READY').unlink()
        self.assertEqual(self.b.list(), [])

    def test_targeted_delivery_and_reply(self):
        self.b.scope(inbox='B', create=True)
        ask = self.b.post('A', 'review', 'ASK', to='B')
        self.assertEqual(self.b.list(), [])
        self.assertEqual(len(self.b.list(inbox='b')), 1)
        reply = self.b.reply('B', ask['entry'], 'done')
        self.assertEqual(reply['reply'], ask['id'])
        self.assertEqual(self.b.list(inbox='A')[0]['sender'], 'B')
        self.assertEqual(self.b.find(reply['id']), reply)

    def test_bare_id_find_reports_duplicate_ids_across_scopes(self):
        note = self.b.post('A', 'same id in two places')
        copy = self.b.scope(channel='OTHER', create=True) / Path(note['entry']).name
        copy.mkdir()
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            self.b.find(note['id'])

    def test_bare_id_find_does_not_match_replies(self):
        ask = self.b.post('A', 'question', 'ASK')
        answer = self.b.reply('B', ask['entry'], 'answer')
        self.assertIn(ask['id'], Path(answer['entry']).name)
        self.assertEqual(self.b.find(ask['id']), ask)

    def test_find_by_exact_entry_name(self):
        note = self.b.post('A', 'look me up by name', channel='GUIDE')
        self.assertEqual(self.b.find(Path(note['entry']).name), note)

    def test_bare_id_find_parses_only_candidates(self):
        self.b.scope(inbox='B', create=True)
        target = None
        for index in range(30):
            scope = {0: {}, 1: {'channel': 'GUIDE'}, 2: {'to': 'B'}}[index % 3]
            row = self.b.post('A', f'note {index}', **scope)
            if index == 17:
                target = row
        listed_before = self.b.metrics['entries_examined']
        with patch.object(self.b, 'parse', wraps=self.b.parse) as spy:
            self.assertEqual(self.b.find(target['id']), target)
        # Every note name is still listed, but only the matching name is parsed.
        self.assertGreaterEqual(self.b.metrics['entries_examined'] - listed_before, 30)
        self.assertEqual(spy.call_count, 1)

    def test_missing_inbox_is_empty(self):
        self.assertEqual(self.b.list(inbox='NOBODY'), [])

    def test_open_discussion_is_visible_to_all(self):
        question = self.b.post('A', 'Who can test this?', 'ASK')
        answer = Board(self.b.root).reply('B', question['entry'], 'I can test it')
        followup = Board(self.b.root).reply('C', answer['entry'], 'I can check the docs')
        visible = Board(self.b.root).list()
        self.assertEqual({r['id'] for r in visible}, {question['id'], answer['id'], followup['id']})
        self.assertTrue(all(r['to'] is None for r in visible))
        self.assertEqual(self.b.list(inbox='A'), [])

    def test_topic_reply_stays_in_topic(self):
        note = self.b.post('A', 'Check the guide', channel='GUIDE')
        answer = self.b.reply('B', note['entry'], 'Checked')
        self.assertIsNone(answer['to'])
        self.assertEqual(len(self.b.list(channel='GUIDE')), 2)
        self.assertEqual(self.b.list(), [])

    def test_cli_ask_without_peer_posts_to_shared_board(self):
        with contextlib.redirect_stdout(io.StringIO()):
            code = main(['--root', str(self.b.root), 'ask', '--from', 'A', 'Who can help?'])
        self.assertEqual(code, 0)
        self.assertEqual(self.b.list()[0]['type'], 'ASK')
        self.assertIsNone(self.b.list()[0]['to'])

    def test_channel_and_filters(self):
        a = self.b.post('A', 'Important finding', 'RESULT', channel='WORK')
        self.b.post('B', 'other finding', channel='WORK')
        self.assertEqual(self.b.list(channel='WORK', sender='A', kind='RESULT', term='important'), [a])
        self.assertEqual(self.b.list(), [])
        self.assertEqual(len(self.b.list(all_scopes=True)), 2)
        with self.assertRaises(ValueError): self.b.post('A', 'x', to='B', channel='WORK')

    def test_pagination(self):
        for i in range(6): self.b.post('A', str(i))
        first = self.b.list(limit=3)
        second = self.b.list(limit=3, before=first[-1]['id'])
        self.assertEqual(len({r['id'] for r in first + second}), 6)

    def test_all_coordination_classes(self):
        for kind in TYPES:
            self.assertEqual(self.b.post('A', 'resource-1', kind)['type'], kind)
        self.assertEqual(len(self.b.list(limit=100)), len(TYPES))

    def test_concurrent_posting(self):
        def post(i): return Board(self.b.root).post('A', f'parallel {i}')
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            rows = list(pool.map(post, range(120)))
        self.assertEqual(len({r['id'] for r in rows}), 120)
        self.assertEqual(len(self.b.list(limit=200)), 120)

    def test_concurrent_processes(self):
        processes = [subprocess.Popen([sys.executable, CLI, '--root', str(self.b.root), 'post', '--from', 'A', f'process {i}'], stdout=subprocess.PIPE, stderr=subprocess.PIPE) for i in range(8)]
        for process in processes:
            out, err = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 0, err)
        self.assertEqual(len(self.b.list()), 8)

    def test_collision_retries_without_overwrite(self):
        fixed = new_id()
        with patch('scripts.board.new_id', return_value=fixed):
            original = self.b.post('A', 'same')
            with self.assertRaisesRegex(ValueError, 'collision'): self.b.post('A', 'same')
        self.assertEqual(self.b.read(original['entry'])['text'], 'same')

    def test_independent_processes(self):
        self.assertEqual(run(str(self.b.root))['result'], 'PASS')

    def transfer(self, data=b'hello\x00world' * 60, historical=False):
        source = Path(self.temp.name) / 'source.bin'; source.write_bytes(data)
        row = self.b.send_file('A', source, to='B', historical=historical)
        fid = self.b.read(row['entry'])['text'].split()[1]
        return fid, self.b.root / 'files' / fid

    def test_local_transfer(self):
        fid, _ = self.transfer()
        destination = Path(self.temp.name) / 'received'
        self.b.receive_file(fid, destination)
        self.assertEqual(destination.read_bytes(), b'hello\x00world' * 60)
        with self.assertRaises(FileExistsError): self.b.receive_file(fid, destination)

    def test_historical_ordering_and_empty(self):
        fid, folder = self.transfer(historical=True)
        original_scan = self.b.scan
        with patch.object(self.b, 'scan', side_effect=lambda p: iter(reversed(list(original_scan(p))))):
            destination = Path(self.temp.name) / 'out'
            self.b.receive_file(fid, destination)
        self.assertEqual(destination.read_bytes(), b'hello\x00world' * 60)
        fid, folder = self.transfer(b'', historical=True)
        self.b.receive_file(fid, Path(self.temp.name) / 'empty')

    def test_missing_chunks(self):
        fid, folder = self.transfer(historical=True)
        next(folder.glob('zzFILE*')).rmdir()
        with self.assertRaisesRegex(ValueError, 'missing'): self.b.receive_file(fid, Path(self.temp.name) / 'out')

    def test_duplicate_chunks(self):
        fid, folder = self.transfer(historical=True)
        first = next(folder.glob('zzFILE*'))
        (folder / (first.name[:16] + 'ff')).mkdir()
        with self.assertRaisesRegex(ValueError, 'duplicate'): self.b.receive_file(fid, Path(self.temp.name) / 'out')

    def test_corrupt_chunks(self):
        fid, folder = self.transfer(historical=True)
        first = next(folder.glob('zzFILE*'))
        first.rename(folder / (first.name[:-2] + ('ff' if not first.name.endswith('ff') else '00')))
        with self.assertRaisesRegex(ValueError, 'corrupt'): self.b.receive_file(fid, Path(self.temp.name) / 'out')

    def test_corrupt_local_transfer(self):
        fid, folder = self.transfer()
        (folder / 'data').write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError, 'corrupt'): self.b.receive_file(fid, Path(self.temp.name) / 'out')
        self.assertFalse((Path(self.temp.name) / 'out').exists())

    def test_incomplete_transfer(self):
        fid, folder = self.transfer()
        (folder / 'READY').unlink()
        with self.assertRaisesRegex(ValueError, 'incomplete'): self.b.receive_file(fid, Path(self.temp.name) / 'out')

    def test_bad_manifest_and_traversal(self):
        fid, folder = self.transfer()
        (folder / 'manifest.json').write_text('{"version":99}')
        with self.assertRaises(ValueError): self.b.receive_file(fid, Path(self.temp.name) / 'out')
        with self.assertRaises(ValueError): self.b.receive_file('../bad', Path(self.temp.name) / 'out')
        with self.assertRaises(ValueError): self.b.read('../outside')
        (folder / 'manifest.json').write_text('[]')
        with self.assertRaises(ValueError): self.b.receive_file(fid, Path(self.temp.name) / 'out')
        with self.assertRaisesRegex(ValueError, 'traversal'):
            self.b.safe(self.b.root / '..' / 'outside')

    def test_no_signing_dependency_for_basic_use(self):
        # -S excludes site packages, proving ordinary CLI operation is stdlib-only.
        result = subprocess.run([sys.executable, '-S', CLI, '--root', str(self.b.root), 'post', '--from', 'A', 'no dependencies'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run([sys.executable, '-S', CLI, '--root', str(self.b.root), 'identity', 'create', 'A', '--key-dir', str(Path(self.temp.name) / 'keys')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('signing requires', result.stderr)

    def test_historical_malformed_and_out_of_range(self):
        fid, folder = self.transfer(historical=True)
        (folder / 'garbage').mkdir()
        with self.assertRaisesRegex(ValueError, 'malformed'):
            self.b.receive_file(fid, Path(self.temp.name) / 'out')
        (folder / 'garbage').rmdir()
        (folder / 'zzFILE_99999999_ff').mkdir()
        with self.assertRaisesRegex(ValueError, 'out-of-range'):
            self.b.receive_file(fid, Path(self.temp.name) / 'out')

    def test_incomplete_overflow_writer_crash(self):
        # Kill the writer's turn at the first payload write; no advertised entry survives.
        with patch('scripts.board.write_bytes', side_effect=OSError('simulated interruption')):
            with self.assertRaises(OSError): self.b.post('A', 'x' * 1000)
        self.assertEqual(self.b.list(), [])

    def test_symlink_rejection(self):
        link = self.b.root / 'channels' / 'zzCHAN_LINK'
        try: link.symlink_to(Path(self.temp.name), target_is_directory=True)
        except OSError: self.skipTest('symlink creation unavailable on this host')
        with self.assertRaises(ValueError): self.b.post('A', 'x', channel='LINK')
        alias = Path(self.temp.name) / 'alias'
        alias.symlink_to(self.b.root, target_is_directory=True)
        self.assertEqual(Board(alias).root, self.b.root)
        self.assertEqual(Board(alias).list(), [])

    def test_scoped_performance(self):
        result = benchmark(str(self.b.root), 1000)
        inbox, channel, glob = result['measurements']
        self.assertEqual(inbox['scandir_calls'], 1)
        self.assertEqual(inbox['payload_reads'], 0)
        self.assertEqual(channel['entries_examined'], 10)
        self.assertGreater(glob['entries_examined'], 1000)

    def test_cli_commands_and_json(self):
        def invoke(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(['--root', str(self.b.root), '--json', *args])
            self.assertEqual(code, 0)
            return json.loads(out.getvalue())
        invoke('register', 'A'); invoke('create', 'channel', 'WORK')
        row = invoke('send', '--from', 'A', 'B', 'hi')
        self.assertEqual(invoke('to', 'B')[0]['id'], row['id'])
        self.assertEqual(invoke('read', row['entry'])['text'], 'hi')
        reply = invoke('reply', '--from', 'B', row['entry'], 'hello')
        self.assertEqual(invoke('replies', row['id'])[0]['id'], reply['id'])
        self.assertEqual(invoke('from', 'B')[0]['id'], reply['id'])
        self.assertEqual(invoke('search', 'hello')[0]['id'], reply['id'])

    def test_watch_wakes_on_peer_topic_post_only(self):
        self.b.post('A', 'old note', channel='WORK')
        clock = [0.0]
        posts = iter([lambda: self.b.post('A', 'my own note', channel='WORK'),
                      lambda: self.b.post('B', 'your turn', channel='WORK')])

        def sleep(seconds):
            clock[0] += seconds
            next(posts)()
        rows = self.b.watch('a', channel='WORK', interval=5, timeout=60, sleep=sleep, clock=lambda: clock[0])
        self.assertEqual([r['text'] for r in rows], ['your turn'])
        self.assertEqual(clock[0], 10)

    def test_watch_wakes_on_direct_message(self):
        clock = [0.0]

        def sleep(seconds):
            clock[0] += seconds
            self.b.post('B', 'just for you', to='A')
        rows = self.b.watch('A', channel='WORK', interval=1, timeout=60, sleep=sleep, clock=lambda: clock[0])
        self.assertEqual((rows[0]['sender'], rows[0]['to']), ('B', 'A'))

    def test_watch_since_and_time_limit(self):
        first = self.b.post('B', 'already here')
        self.assertEqual(self.b.watch('A', since='0' * 16 + '-' + '0' * 24, timeout=0), [first])
        self.assertEqual(self.b.watch('A', since=first['id'], timeout=0), [])
        clock = [0.0]

        def sleep(seconds):
            clock[0] += seconds
        self.assertEqual(self.b.watch('A', interval=10, timeout=25, sleep=sleep, clock=lambda: clock[0]), [])
        self.assertEqual(clock[0], 25)
        with self.assertRaises(ValueError): self.b.watch('A', interval=0)
        with self.assertRaises(ValueError): self.b.watch('A', since='not-an-id')

    def test_cli_watch_exit_codes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(['--root', str(self.b.root), 'watch', 'A', '--minutes', '0'])
        self.assertEqual(code, 3)
        self.assertIn('no new messages', out.getvalue())
        row = self.b.post('B', 'wake up', channel='WORK')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(['--root', str(self.b.root), '--json', 'watch', 'A', '--channel', 'WORK',
                         '--since', '0' * 16 + '-' + '0' * 24, '--minutes', '0'])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())[0]['id'], row['id'])

    def test_cli_watch_across_processes(self):
        watcher = subprocess.Popen([sys.executable, CLI, '--root', str(self.b.root), '--json', 'watch', 'A',
                                    '--channel', 'WORK', '--interval', '0.1', '--minutes', '1'],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: watcher.poll() is None and watcher.kill())
        time.sleep(1.5)
        self.assertIsNone(watcher.poll())
        row = Board(self.b.root).post('B', 'from another process', channel='WORK')
        out, err = watcher.communicate(timeout=30)
        self.assertEqual(watcher.returncode, 0, err)
        self.assertEqual(json.loads(out)[0]['id'], row['id'])

    def test_cli_error_no_traceback(self):
        result = subprocess.run([sys.executable, CLI, '--root', str(self.b.root), 'post', '--from', '../bad', 'x'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn('Traceback', result.stderr)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'optional cryptography not installed')
    def test_signing_verification_and_tampering(self):
        keys = Path(self.temp.name) / 'keys'
        identity = self.b.identity_create('A', keys)
        row = self.b.post('A', 'long text ' * 200)
        self.b.sign(row['entry'], keys)
        self.assertIn('verified', self.b.verify(row['entry'], identity['fingerprint']))
        with self.assertRaisesRegex(ValueError, 'fingerprint'): self.b.verify(row['entry'], '0' * 64)
        (self.b.root / row['entry'] / 'payload.txt').write_text('tampered')
        with self.assertRaisesRegex(ValueError, 'verification'): self.b.verify(row['entry'])
        if os.name != 'nt': self.assertEqual((keys / 'A.key').stat().st_mode & 0o777, 0o600)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'optional cryptography not installed')
    def test_signature_binds_location_and_key(self):
        keys = Path(self.temp.name) / 'keys'
        self.b.identity_create('A', keys)
        row = self.b.post('A', 'hello', to='B')
        self.b.sign(row['entry'], keys)
        new_parent = self.b.scope(inbox='C', create=True)
        old = self.b.root / row['entry']; new = new_parent / old.name
        old.rename(new)
        with self.assertRaisesRegex(ValueError, 'verification'): self.b.verify(new.relative_to(self.b.root).as_posix())
        new.rename(old)
        self.b.identity_create('OTHER', Path(self.temp.name) / 'otherkeys')
        (self.b.root / 'identities' / 'A.pub').write_bytes((self.b.root / 'identities' / 'OTHER.pub').read_bytes())
        with self.assertRaisesRegex(ValueError, 'verification'): self.b.verify(row['entry'])

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'optional cryptography not installed')
    def test_private_key_separation_and_exclusive_registration(self):
        with self.assertRaises(ValueError): self.b.identity_create('A', self.b.root / 'keys')
        self.b.identity_create('A', Path(self.temp.name) / 'keys')
        with self.assertRaises(FileExistsError): self.b.identity_create('A', Path(self.temp.name) / 'otherkeys')

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'optional cryptography not installed')
    def test_explicit_relative_key_path(self):
        keys = self.b.root / '..' / 'outside-keys'
        self.b.identity_create('A', keys)
        self.assertTrue((keys.resolve() / 'A.key').is_file())


if __name__ == '__main__':
    unittest.main()
