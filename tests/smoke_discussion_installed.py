"""Exercise a complete synthetic discussion using an installed wheel, outside source."""
import json
import os
import sysconfig
from pathlib import Path
import subprocess
import sys
import tempfile

from agent_message_board import discussion


def run():
    assert 'site-packages' in Path(discussion.__file__).resolve().parts, 'Install the wheel first'
    executable = Path(sysconfig.get_path('scripts')) / ('agent-discussion.exe' if os.name == 'nt' else 'agent-discussion')
    hidden = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
    with tempfile.TemporaryDirectory(prefix='ad-wheel-') as temporary:
        root = Path(temporary) / 'b'
        subprocess.run([str(executable), '--root', str(root), 'start', 'SMOKE', '--topic',
                        'Synthetic packaging check', '--participants', 'A', 'B'],
                       cwd=temporary, capture_output=True, check=True, timeout=15, **hidden)
        d = discussion.Discussion(root)
        payload = {'answer': 'A', 'rationale': 'fixture', 'evidence': [], 'uncertainties': []}
        a = d.submit('SMOKE', 'A', 'proposal', payload, 'a')
        b = d.submit('SMOKE', 'B', 'proposal', dict(payload, answer='B'), 'b')
        assert not any(r['author'] == 'A' for r in d.read('SMOKE', 'B')['records'])
        d.advance('SMOKE', 'proposal')
        concern = d.submit('SMOKE', 'B', 'review', {'target': a['id'], 'assessment': 'Needs check',
                            'concern': True, 'evidence': []}, 'br')
        d.submit('SMOKE', 'A', 'review', {'target': b['id'], 'assessment': 'No material issue',
                  'concern': False, 'evidence': []}, 'ar')
        d.advance('SMOKE', 'review')
        d.submit('SMOKE', 'A', 'response', {'target': concern['id'], 'answer': 'Fixture response',
                  'evidence': ['synthetic fixture']}, 'response')
        d.submit('SMOKE', 'HOST', 'verification', {'target': concern['id'], 'result': 'supported',
                  'summary': 'Synthetic independent check', 'evidence': ['synthetic fixture']}, 'check')
        d.submit('SMOKE', 'HOST', 'decision', {'answer': 'Fixture complete', 'rationale': 'Packaging works',
                  'evidence': ['synthetic fixture'], 'resolved': [concern['id']], 'unresolved': []}, 'decision')
        status = subprocess.run([str(executable), '--root', str(root), 'status', 'SMOKE'],
                                cwd=temporary, capture_output=True, text=True, check=True, timeout=15, **hidden)
        assert json.loads(status.stdout)['phase'] == 'closed'
        ids = [r['id'] for r in d.read('SMOKE', 'HOST', unread=True)['records']]
        d.acknowledge('SMOKE', 'HOST', ids)
        assert d.read('SMOKE', 'HOST', unread=True)['records'] == []
        d.sync('SMOKE')
        assert len(d.board.list(channel='SMOKE', limit=1000)) == len(ids) == 10
    print('PASS: installed CLI, independent staging, review, response, verification, decision, receipts and projection')


if __name__ == '__main__':
    run()
