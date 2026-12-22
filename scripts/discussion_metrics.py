"""Small offline evaluation adapter derived from DebateLLM's voting/agent metrics.

Copyright 2023 InstaDeep Ltd. All rights reserved.
Licensed under the Apache License, Version 2.0; see third_party/DebateLLM/LICENSE.
Modified 2026: standard-library implementation, explicit ties, missing-data handling,
and evidence-bound denominators. No historical model prices or NumPy dependency.
"""
from collections import Counter, defaultdict
import argparse
import json
import math
from pathlib import Path


def vote(answers):
    if not isinstance(answers, list) or not answers or any(not isinstance(a, str) or not a.strip() for a in answers):
        raise ValueError('answers must be nonempty strings')
    counts = Counter(answers)
    count = max(counts.values())
    winners = sorted(answer for answer, n in counts.items() if n == count)
    return {'winners': winners, 'votes': count, 'tied': len(winners) > 1}


def evaluate(cases):
    """Each case has an ID, optional gold string, and named arms with final answers."""
    if not isinstance(cases, list):
        raise ValueError('cases must be a JSON list')
    arms = defaultdict(list)
    seen = set()
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get('id'), str) or not case['id'].strip() or case['id'] in seen:
            raise ValueError('case IDs must be unique nonempty strings')
        seen.add(case['id'])
        gold = case.get('gold')
        if gold is not None and (not isinstance(gold, str) or not gold.strip()):
            raise ValueError('gold must be a nonempty string or null; use null for unknown answers')
        if not isinstance(case.get('arms'), dict) or not case['arms']:
            raise ValueError('each case needs named arms')
        for name, arm in case['arms'].items():
            if not isinstance(name, str) or not name.strip() or not isinstance(arm, dict) or not isinstance(arm.get('final'), str):
                raise ValueError('each arm needs a final answer string')
            initial = arm.get('initial', [])
            finals = arm.get('agent_final', [])
            if not isinstance(initial, list) or not isinstance(finals, list) or any(not isinstance(x, str) for x in initial + finals):
                raise ValueError('agent answers must be lists of strings')
            if finals and len(initial) != len(finals):
                raise ValueError('initial and agent_final must align by participant')
            usage = arm.get('usage', {})
            if not isinstance(usage, dict):
                raise ValueError('usage must be an object; use null values for unknown measurements')
            for value in usage.values():
                if value is not None and (type(value) not in (int, float) or value < 0 or (isinstance(value, float) and not math.isfinite(value))):
                    raise ValueError('usage measurements must be finite nonnegative numbers or null')
            arms[name].append((gold, arm))
    result = {}
    for name, rows in arms.items():
        scored = [(g, a) for g, a in rows if g is not None]
        eligible = flips = 0
        for gold, arm in scored:
            for first, last in zip(arm.get('initial', []), arm.get('agent_final', [])):
                if first == gold:
                    eligible += 1
                    flips += last != gold
        sums = {}
        for key in ('input_tokens', 'output_tokens', 'seconds', 'cost'):
            values = [a.get('usage', {}).get(key) for _, a in rows]
            sums[key] = sum(values) if all(v is not None for v in values) else None
        result[name] = {'cases': len(rows), 'scored_cases': len(scored),
                        'correct': sum(a['final'] == g for g, a in scored),
                        'accuracy': sum(a['final'] == g for g, a in scored) / len(scored) if scored else None,
                        'initially_correct_agents_with_final': eligible, 'correct_to_incorrect': flips,
                        'correct_to_incorrect_rate': flips / eligible if eligible else None,
                        'usage_totals': sums}
    return {'arms': result, 'comparison_note': 'Exact-match, supplied gold only. Match case sets/budgets before comparing arms; missing usage stays unknown.'}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('file', type=Path, help='JSON list of cases with named arms')
    a = p.parse_args(argv)
    try:
        print(json.dumps(evaluate(json.loads(a.file.read_text(encoding='utf-8-sig'))), indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        p.exit(2, str(exc) + '\n')


if __name__ == '__main__':
    main()
