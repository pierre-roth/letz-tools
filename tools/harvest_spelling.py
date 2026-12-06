#!/usr/bin/env python3
"""Collect the official spelling service's per-word metadata (maintainer action).

The public LOD API (https://lod.lu/api/doc, published as CC0 open data) answers
`check-words` with each word's validity and n-rule metadata. spellchecker.lu's
editor combines that metadata with the neighbouring word. This script asks once
for every form in the official word list, at the editor's own batch size, so
the packaged skill can replay the same metadata without sending anyone's text
anywhere. It resumes after interruption and stops on errors.

A second pass asks about the capitalised form of every lower-case list form
(«Hien» for «hien»): the service accepts those, but only sometimes gives them
the n-rule data of the lower-case word.

    python tools/harvest_spelling.py            # about fifteen minutes for a full run
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / 'build' / 'sources'
WORDS = SOURCES / 'spellchecker' / 'lb_LU_unmunched.dic'
OUT = SOURCES / 'spelling-metadata.tsv'
API = 'https://lod.lu/api/lb/spellchecker/check-words'
HEADERS = {'User-Agent': 'LetzTools/0.2 (offline data build; github.com/pierre-roth/letz-tools)',
           'Content-Type': 'application/json', 'Accept': 'application/json'}
BATCH = 200          # the published editor's limit
WORKERS = 4          # parallel requests
INTERVAL = 0.15      # seconds between requests; the script stops on 403/429
FIELDS = ('correct', 'n_rule_applicable', 'n_rule_reversible', 'n_rule_applicable_for_previous_word')


def list_words():
    return [w for w in WORDS.read_text(encoding='utf-8').split('\n')[1:] if w]


def ask(batch):
    body = json.dumps({'words': batch}, ensure_ascii=False).encode('utf-8')
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(API, data=body, headers=HEADERS), timeout=60) as reply:
                results = json.load(reply)['results']
            if not isinstance(results, dict):
                raise ValueError('unexpected reply shape')
            return results
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as error:
            code = getattr(error, 'code', None)
            if code in (403, 429) or attempt == 3:
                raise SystemExit(f'Stopped: {error!r}. Rerun later to resume.')
            time.sleep(15 * (attempt + 1))


def collected():
    rows = {}
    if OUT.exists():
        for line in OUT.read_text(encoding='utf-8').split('\n'):
            if line:
                word, *fields = line.split('\t')
                rows[word] = fields
    return rows


def capitalised(words):
    """«Hien» for «hien», where the list does not have the capitalised form itself."""
    listed = set(words)
    forms = (w[0].upper() + w[1:] for w in words if w[0].islower() and w[1:] == w[1:].lower() and len(w) > 1)
    return sorted({form for form in forms if form not in listed})


def main():
    words = list_words()
    harvest(words, 'forms')
    harvest(capitalised(words), 'capitalised forms outside the list')
    print('complete', flush=True)


def harvest(words, label):
    done = set(collected())
    todo = [w for w in words if w not in done]
    print(f'{len(words)} {label}, {len(words) - len(todo)} already collected, {len(todo)} to ask', flush=True)
    batches = [todo[start:start + BATCH] for start in range(0, len(todo), BATCH)]
    lock = threading.Lock()
    finished = 0

    def work(batch):
        results = ask(batch)
        lines = []
        for word in batch:
            row = results.get(word)
            if not isinstance(row, dict) or any(type(row.get(k)) is not bool for k in FIELDS):
                raise SystemExit(f'Stopped: no usable metadata for {word!r}.')
            variant = row.get('n_rule_variant') or ''
            if '\t' in word or '\n' in variant or '\t' in variant:
                raise SystemExit(f'Stopped: unexpected characters for {word!r}.')
            lines.append('\t'.join([word, *('1' if row[k] else '0' for k in FIELDS), variant]) + '\n')
        time.sleep(INTERVAL)
        return lines

    with OUT.open('a', encoding='utf-8') as out, ThreadPoolExecutor(WORKERS) as pool:
        for lines in pool.map(work, batches):
            with lock:
                out.writelines(lines)
                out.flush()
                finished += 1
                if finished % 100 == 0:
                    print(f'{finished}/{len(batches)} batches', flush=True)


if __name__ == '__main__':
    sys.exit(main())
