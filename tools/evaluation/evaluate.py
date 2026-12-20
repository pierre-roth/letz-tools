"""Export shuffled prompts, then compare returned plain texts to the development key."""
import argparse
import json
from pathlib import Path
import random
import unicodedata

INSTRUCTION = ('Proofread each Luxembourgish draft independently. Correct only errors. '
               'Keep valid wording, punctuation, names and formatting. Return a JSON object '
               'mapping each ID to its final text without commentary.')


def cases():
    items = []
    for line in Path(__file__).with_name('cases.txt').read_text(encoding='utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        draft, _, key = line.partition('\t')
        kind = 'open' if draft.startswith('?') else 'edit' if key else 'clean'
        items.append((kind, draft.removeprefix('?'), key or draft))
    random.Random(501).shuffle(items)
    return {f'L{i:03d}': item for i, item in enumerate(items, 1)}


def score(answers):
    data = cases()
    if not isinstance(answers, dict) or answers.keys() != data.keys():
        raise ValueError('Expected one answer for every exported ID')
    results = {kind: {'exact': 0, 'total': 0, 'inspect': []} for kind in ['clean', 'edit']}
    review = []
    for uid, (kind, draft, key) in data.items():
        answer = answers[uid]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError(f'Empty or non-text answer for {uid}')
        if kind == 'open':
            review.append(dict(id=uid, task=draft, criteria=key, answer=answer))
            continue
        group = results[kind]
        group['total'] += 1
        if unicodedata.normalize('NFC', answer) == key:
            group['exact'] += 1
        else:
            group['inspect'].append(dict(id=uid, draft=draft, expected=key, answer=answer))
    return {**results, 'open_review': review}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('answers', type=Path, nargs='?', help='JSON object of ID to final text. Omit to export prompts.')
    args = parser.parse_args()
    if args.answers:
        result = score(json.loads(args.answers.read_text(encoding='utf-8')))
    else:
        data = cases()
        result = {'instruction': INSTRUCTION,
                  'proofread': {uid: draft for uid, (kind, draft, _) in data.items() if kind != 'open'},
                  'open': {uid: draft for uid, (kind, draft, _) in data.items() if kind == 'open'}}
    print(json.dumps(result, ensure_ascii=False, indent=2))
