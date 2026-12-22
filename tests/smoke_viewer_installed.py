"""Run with an isolated environment's Python after installing the built wheel."""
import hashlib
import json
import os
import sysconfig
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request

from agent_message_board.board import Board
from agent_message_board import viewer


def run():
    installed = Path(viewer.__file__).resolve()
    assert 'site-packages' in installed.parts, 'Use the installed wheel, not source imports'
    executable = Path(sysconfig.get_path('scripts')) / ('board-viewer.exe' if os.name == 'nt' else 'board-viewer')
    hidden = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
    with tempfile.TemporaryDirectory(prefix='amb-wheel-') as temporary:
        work = Path(temporary)
        board = Board(work / 'b')
        board.init()
        body = 'Synthetic installed-wheel test. ' * 80
        board.post('WRITER', body, channel='REVIEW')
        before = {p.relative_to(board.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in board.root.rglob('*') if p.is_file()}
        subprocess.run([str(executable), '--help'], cwd=work, capture_output=True, check=True, timeout=15, **hidden)
        process = subprocess.Popen([str(executable), '--root', str(board.root), '--port', '0'],
                                   cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **hidden)
        try:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(process.stdout.readline)
                try:
                    line = future.result(timeout=15)
                except concurrent.futures.TimeoutError:
                    process.terminate()
                    raise AssertionError('Viewer did not print its local URL in time') from None
            match = re.fullmatch(r'Agent Room: (http://127\.0\.0\.1:\d+/)\s*', line)
            assert match, 'Expected local viewer URL'
            url = match[1]
            for path in ('', 'app.js', 'style.css', 'api/state'):
                with urllib.request.urlopen(url + path, timeout=10) as response:
                    assert response.status == 200
                    content = response.read()
                    if path == 'api/state':
                        state = json.loads(content)
                        assert state['messages'][0]['text'] == body
                        assert state['read_only'] and not state['coverage']['limited']
            after = {p.relative_to(board.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in board.root.rglob('*') if p.is_file()}
            assert before == after, 'Reader changed the board'
        finally:
            process.terminate()
            process.communicate(timeout=10)
    print('PASS: installed CLI, all bundled assets, full payload, read-only board, outside-checkout startup')


if __name__ == '__main__':
    run()
