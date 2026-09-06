"""Measure real scoped filesystem reads and returned bytes; no token estimates."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.board import Board, render


def benchmark(root, count):
    b = Board(root); b.init()
    start = time.perf_counter()
    for i in range(count):
        b.post('GEN', f'finding {i}', channel=f'T{i % 100}')
    for i in range(12):
        b.post('GEN', f'private finding {i}', to='READER')
    generation = time.perf_counter() - start
    results = []
    for label, kw in [('inbox', {'inbox': 'READER'}), ('channel', {'channel': 'T0'}), ('global', {'all_scopes': True})]:
        b.metrics = dict(scandir_calls=0, entries_examined=0, payload_reads=0)
        start = time.perf_counter(); rows = b.list(**kw)
        elapsed = time.perf_counter() - start
        results.append(dict(query=label, **b.metrics, returned_messages=len(rows),
                            returned_bytes=len((render(rows) + '\n').encode('utf-8')), elapsed_seconds=round(elapsed, 6)))
    assert results[0]['scandir_calls'] == 1 and results[0]['entries_examined'] == 12
    assert results[1]['scandir_calls'] == 1
    return dict(synthetic_messages=count+12, generation_seconds=round(generation, 3), measurements=results,
                metric_scope='Python scandir invocations and yielded entries, not kernel syscalls; VERSION metadata reads excluded')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--messages', type=int, default=10000)
    a = p.parse_args()
    if not 100 <= a.messages <= 100000:
        p.error('--messages must be 100–100000')
    with tempfile.TemporaryDirectory(prefix='amb-') as root:
        print(json.dumps(benchmark(root, a.messages), indent=2))
