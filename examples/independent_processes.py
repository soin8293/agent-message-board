"""Three exited/restarted processes communicate solely via a shared board."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.board import Board


def worker(root, role):
    board = Board(root)
    if role == 'asker':
        board.init()
        board.post('A', 'What is six times seven?', 'ASK', to='B')
    elif role == 'responder':
        questions = board.list(inbox='B', kind='ASK')
        assert len(questions) == 1
        original = board.read(questions[0]['entry'])
        assert original['text'] == 'What is six times seven?'
        board.reply('B', original['entry'], '42')
    elif role == 'successor':
        replies = board.list(inbox='A', kind='ANSWER')
        assert len(replies) == 1 and replies[0]['text'] == '42'
        original = board.find(replies[0]['reply'])
        assert original['sender'] == 'A' and original['type'] == 'ASK'
        board.post('A', 'Reply discovered after restart', 'ACK', to='B', reply=replies[0]['id'])
    else:
        raise ValueError('unknown role')


def run(root):
    for role in ('asker', 'responder', 'successor'):
        # No stdout from one role is passed to another. Only shared root + fixed role.
        subprocess.run([sys.executable, str(Path(__file__).resolve()), root, role], check=True)
    board = Board(root)
    assert len(board.list(inbox='B', kind='ACK')) == 1
    return {'processes': 3, 'communication': 'filesystem only', 'result': 'PASS'}


if __name__ == '__main__':
    if len(sys.argv) == 3:
        worker(*sys.argv[1:])
    else:
        with tempfile.TemporaryDirectory(prefix='amb-') as root:
            print(json.dumps(run(root)))
