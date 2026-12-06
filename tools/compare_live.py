#!/usr/bin/env python3
"""Compare the bundled, offline spelling check with the live official service.

Maintainer action; the packaged skill never does this. With --examples and
--typos only public material is sent: example sentences from the bundled LOD
data and generated typos of list words. The words of any file you pass are
sent to the service too, so pass only text that may leave this machine.

    python tools/compare_live.py --examples 2000        # findings on LOD example sentences
    python tools/compare_live.py --typos 200            # suggestions for generated typos
    python tools/compare_live.py draft.txt other.txt    # your own plain-text files

Live answers are cached in build/live/ so a rerun asks only for new words.
Both sides use the editor's mechanics: the live side with the service's answer
for every word of the text, the offline side with the bundled data. The
findings must be the same; any difference, or a word the service did not
answer for, makes the run fail.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills' / 'luxembourgish-writing' / 'scripts'))

from letztools import spelling  # noqa: E402
from letztools.data import records  # noqa: E402

API = 'https://lod.lu/api/lb/spellchecker/'
HEADERS = {'User-Agent': 'LetzTools/0.2 (offline data check; github.com/pierre-roth/letz-tools)',
           'Content-Type': 'application/json', 'Accept': 'application/json'}
CACHE = ROOT / 'build' / 'live'
BATCH = 200


def call(path, body=None):
    request = urllib.request.Request(API + path, data=body, headers=HEADERS)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as reply:
                return json.load(reply)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            if getattr(error, 'code', None) in (403, 429) or attempt == 2:
                raise SystemExit(f'Stopped: {error!r}')
            time.sleep(5 * (attempt + 1))


def cached(name):
    path = CACHE / name
    return path, (json.loads(path.read_text(encoding='utf-8')) if path.exists() else {})


def live_metadata(tokens):
    path, known = cached('check-words.json')
    todo = [t for t in dict.fromkeys(tokens) if t not in known]
    for start in range(0, len(todo), BATCH):
        batch = todo[start:start + BATCH]
        results = call('check-words', json.dumps({'words': batch}, ensure_ascii=False).encode('utf-8'))['results']
        known.update({word: results.get(word) for word in batch})
        time.sleep(0.15)
    if todo:
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(known, ensure_ascii=False), encoding='utf-8')
    return known


def live_suggestions(words):
    path, known = cached('suggestions.json')
    todo = [w for w in dict.fromkeys(words) if w not in known]
    for word in todo:
        known[word] = call('suggestions/' + urllib.parse.quote(word, safe=''))
        time.sleep(0.15)
    if todo:
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(known, ensure_ascii=False), encoding='utf-8')
    return known


def lod_examples(count, seed):
    sentences = sorted({example['text'] for entry in records('lod') for structure in entry['structures']
                        for unit in structure['units'] for meaning in unit['meanings']
                        for example in meaning.get('examples', []) if example.get('text')})
    random.Random(seed).shuffle(sentences)
    return sentences[:count]


def typos(count, seed):
    """One random slip (drop, double, swap or replace a letter) in common-length list words."""
    rng = random.Random(seed)
    words = spelling.word_list()
    pool = sorted(w for w in list(words.plain) + list(words.flags) if 5 <= len(w) <= 12 and w.isalpha())
    made = {}
    while len(made) < count:
        word = rng.choice(pool)
        index = rng.randrange(1, len(word) - 1)
        kind = rng.choice('drop double swap replace'.split())
        if kind == 'drop':
            typo = word[:index] + word[index + 1:]
        elif kind == 'double':
            typo = word[:index] + word[index] + word[index:]
        elif kind == 'swap':
            typo = word[:index] + word[index + 1] + word[index] + word[index + 2:]
        else:
            typo = word[:index] + rng.choice('aeiounrstlë') + word[index + 1:]
        if typo != word and not words.accepts(typo):
            made[typo] = word
    return made


def compare_findings(texts):
    words = spelling.word_list()
    tokens = [s['text'] for text in texts for s in spelling.tokenize(text) if not s['separator']]
    live_meta = live_metadata(tokens)
    offline_meta = {token: words.metadata(token) for token in dict.fromkeys(tokens)}
    unanswered = sorted(token for token in set(tokens) if not isinstance(live_meta.get(token), dict)
                        or type(live_meta[token].get('correct')) is not bool)
    counts, different = {'spelling': 0, 'n_rule': 0}, []
    for text in texts:
        spans = spelling.tokenize(text)
        _, live = spelling.assemble(text, live_meta, {}, spans)
        _, offline = spelling.assemble(text, offline_meta, {}, spans)
        key = lambda f: (f['start'], f['end'], f['type'], tuple(f['suggestions']) if f['type'] == 'n_rule' else ())
        live_set, offline_set = {key(f): f for f in live}, {key(f): f for f in offline}
        for item in live_set.keys() & offline_set.keys():
            counts[item[2]] += 1
        for side, only in (('live only', live_set.keys() - offline_set.keys()), ('offline only', offline_set.keys() - live_set.keys())):
            for item in sorted(only):
                finding = (live_set if side == 'live only' else offline_set)[item]
                different.append((side, finding['type'], finding['text'], finding['suggestions'],
                                  finding.get('following_word'), finding['context'].strip()))
    print(f'{len(texts)} texts, {len(tokens)} word occurrences, {len(set(tokens))} distinct')
    print(f"identical findings: {counts['spelling']} spelling, {counts['n_rule']} n-rule")
    print(f'differences: {len(different)}')
    for row in different[:40]:
        print('    ', row)
    if unanswered:
        print(f'no live answer for {len(unanswered)} words, for example {unanswered[:10]}: the comparison is incomplete')
    return not different and not unanswered


def compare_suggestions(made):
    words = spelling.word_list()
    live = live_suggestions(made)
    asked = top = within = intended = live_intended = 0
    misses = []
    for typo, word in made.items():
        if not isinstance(live.get(typo), list):
            raise SystemExit(f'No live suggestions answer for {typo!r}; the comparison is incomplete.')
        theirs = [s for s in live[typo] if isinstance(s, str)]
        ours = words.suggest(typo, 8)
        intended += word in ours
        live_intended += word in theirs[:8]
        if theirs:
            asked += 1
            top += bool(ours) and ours[0] == theirs[0]
            within += theirs[0] in ours
            if theirs[0] not in ours:
                misses.append((typo, word, theirs[:3], ours[:3]))
    total = len(made)
    print(f'{total} generated typos; the intended word is among 8 suggestions: offline {intended}, live {live_intended}')
    print(f'live returned suggestions for {asked}; same first suggestion: {top}; live first suggestion among offline 8: {within}')
    for row in misses[:15]:
        print('    ', row)


def main():
    options = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    options.add_argument('files', nargs='*', type=Path)
    options.add_argument('--examples', type=int, default=0, help='number of LOD example sentences to check')
    options.add_argument('--typos', type=int, default=0, help='number of generated typos to compare suggestions for')
    options.add_argument('--seed', type=int, default=1)
    args = options.parse_args()
    texts = [path.read_text(encoding='utf-8') for path in args.files]
    if args.examples:
        texts += lod_examples(args.examples, args.seed)
    clean = True
    if texts:
        clean = compare_findings(texts)
    if args.typos:
        compare_suggestions(typos(args.typos, args.seed))
    if not texts and not args.typos:
        options.error('give files, --examples or --typos')
    return 0 if clean else 1


if __name__ == '__main__':
    raise SystemExit(main())
