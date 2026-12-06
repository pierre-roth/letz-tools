"""JSON interface shared by ChatGPT, Claude, Gemini and local agent runtimes."""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from .data import DataError
from .lod import LANGUAGES, VARIANT_LISTS, Dictionary
from .orthography import OrthographyGuide
from .spelling import Spellchecker

MAX_MEANINGS, MAX_EXAMPLES, MAX_BOX_ITEMS, MAX_FINDINGS = 6, 2, 8, 200
ROW_WIDTH = 320                             # one finding, example or table row per line
COMPACT_LANGUAGES = ('de', 'fr', 'en')      # shown for a Luxembourgish search; --full adds pt and nl


def compact_source(source):
    """One line of provenance instead of the full record."""
    if not isinstance(source, dict):
        return source
    parts = [source.get('name') or source.get('title'), source.get('version'), source.get('licence'),
             source.get('resource_published') and 'published ' + source['resource_published'],
             source.get('url') or source.get('landing_url')]
    return '; '.join(part for part in parts if part)


def compact_lookup(result):
    """Trim long entries; `--full` returns every sense, example, language and infobox."""
    result = copy.deepcopy(result)
    searched = result.get('language', 'lb')
    languages = COMPACT_LANGUAGES if searched == 'lb' else (searched,)
    for entry in result.get('entries', []):
        meanings = entry.get('meanings', [])
        entry['meanings_total'] = len(meanings)
        # Senses that matched a translation search come first.
        meanings = [m for m in meanings if m.get('matches_search')] + [m for m in meanings if not m.get('matches_search')]
        entry['meanings'] = meanings[:MAX_MEANINGS if searched == 'lb' else 3]
        for meaning in entry['meanings']:
            meaning.pop('id', None)
            meaning['translations'] = {k: v for k, v in meaning.get('translations', {}).items() if k in languages}
            examples = meaning.get('examples', [])
            if len(examples) > MAX_EXAMPLES:
                meaning['examples_total'] = len(examples)
                meaning['examples'] = examples[:MAX_EXAMPLES]
        boxes = []
        for box in entry.get('infoboxes', []):
            # Variant lists are already given under `variants`.
            lists = [group for group in box.get('lists', []) if group.get('type') not in VARIANT_LISTS]
            for group in lists:
                if len(group['items']) > MAX_BOX_ITEMS:
                    group['items_total'] = len(group['items'])
                    group['items'] = group['items'][:MAX_BOX_ITEMS]
            if lists:
                box['lists'] = lists
            else:
                box.pop('lists', None)
            if lists or box.get('text') or box.get('notes') or box.get('external'):
                boxes.append(box)
        entry['infoboxes'] = boxes
        for key in ('categories', 'synonym_groups', 'other_synonyms') + tuple(k for k in ('variants', 'infoboxes') if not entry.get(k)):
            entry.pop(key, None)
    if 'source' in result:
        result['source'] = compact_source(result['source'])
    if result.get('entries'):
        result['view'] = 'compact; --full gives every sense, example and language'
        if result.get('total_matches', 0) > len(result['entries']):
            result['view'] += f"; --limit N lists more of the {result['total_matches']} matching entries"
    return result


def compact_forms(result):
    for entry in result.get('entries', []):
        for key in ['meanings', 'infoboxes', 'synonym_groups', 'other_synonyms', 'categories', 'variants']:
            entry.pop(key, None)
        for key in ['conjugation', 'declension', 'plural']:
            if not entry[key]:
                del entry[key]
    if not any(entry.get('conjugation') for entry in result.get('entries', [])):
        result.pop('person_labels', None)
    return result


def several(results):
    """One query keeps its own result; several come back as a list under one source line."""
    if len(results) == 1:
        return results[0]
    source = next((compact_source(r['source']) for r in results if 'source' in r), None)
    for result in results:
        result.pop('source', None)
    failed = [r for r in results if r.get('status') == 'unavailable']
    return {'status': 'unavailable' if failed else 'ok', 'results': results, **({'source': source} if source else {}),
            **({'error': failed[0].get('error', '')} if failed else {})}


def limit_findings(result, maximum):
    """A long text with one repeated mistake must not flood the reader."""
    findings = result.get('findings', [])
    result['findings_total'] = len(findings)
    if len(findings) > maximum:
        result['findings'] = findings[:maximum]
        result['note'] = f'The first {maximum} of {len(findings)} findings; --max-findings N lists more.'
    return result


def render(value, depth=0, width=110):
    """JSON that stays readable and short: small containers stay on one line."""
    flat = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (dict, list)) or not value or len(flat) + 2 * depth <= width:
        return flat
    pad, end = '  ' * (depth + 1), '  ' * depth
    if isinstance(value, dict):
        parts = [f'{pad}{json.dumps(key, ensure_ascii=False)}: {render(item, depth + 1, width)}' for key, item in value.items()]
        return '{\n' + ',\n'.join(parts) + '\n' + end + '}'
    rows = [json.dumps(item, ensure_ascii=False) if isinstance(item, dict) else None for item in value]
    return '[\n' + ',\n'.join(pad + (row if row and len(row) <= ROW_WIDTH else render(item, depth + 1, width))
                               for item, row in zip(value, rows)) + '\n' + end + ']'


def read_text(source):
    """The draft exactly as given: no newline translation, so offsets stay true."""
    data = sys.stdin.buffer.read() if str(source) == '-' else Path(source).read_bytes()
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError('The text must be UTF-8.') from None


def parser():
    root = argparse.ArgumentParser(description='LëtzTools: the official Luxembourgish spellchecker data, dictionary and orthography guide, offline. JSON output.')
    commands = root.add_subparsers(dest='command', required=True)
    check = commands.add_parser('check', help='What spellchecker.lu would mark in a text')
    source = check.add_mutually_exclusive_group(required=True)
    source.add_argument('--text', help='Plain text (prefer --file for longer drafts)')
    source.add_argument('--file', help='UTF-8 text file; use - for stdin')
    check.add_argument('--offsets', action='store_true', help='Add start and end of each finding (code points, end exclusive)')
    check.add_argument('--tokens', action='store_true', help='Include every token and its metadata')
    check.add_argument('--max-findings', type=int, default=MAX_FINDINGS)
    lookup = commands.add_parser('lookup', help='LOD meanings, usage, register and variants')
    lookup.add_argument('query', nargs='+', help='one or more words or quoted expressions')
    lookup.add_argument('--language', choices=LANGUAGES, default='lb', help='search the translations in this language instead')
    lookup.add_argument('--limit', type=int, help='entries to return (default 3, or 5 for a translation search)')
    lookup.add_argument('--full', action='store_true')
    forms = commands.add_parser('forms', help='LOD inflection and conjugation tables')
    forms.add_argument('query', nargs='+', help='one or more words')
    examples = commands.add_parser('examples', help='LOD example sentences that contain a word or phrase')
    examples.add_argument('phrase')
    examples.add_argument('--limit', type=int, default=10)
    rules = commands.add_parser('rules', help='Search the official orthography guide')
    rules.add_argument('query')
    rules.add_argument('--limit', type=int, default=4, help='sections to return (default 4, at most 5)')
    rule = commands.add_parser('rule', help='Read a numbered official orthography section')
    rule.add_argument('section')
    contents = commands.add_parser('contents', help='List the sections of the orthography guide')
    contents.add_argument('chapter', nargs='?', help='a chapter or section number, for example 6')
    return root


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    args = parser().parse_args(argv)
    try:
        if args.command == 'check':
            if args.max_findings < 1:
                raise ValueError('--max-findings must be at least 1')
            text = args.text if args.text is not None else read_text(args.file)
            result = limit_findings(Spellchecker().check(text, include_tokens=args.tokens), args.max_findings)
            if not args.offsets:
                for finding in result['findings']:
                    del finding['start'], finding['end']
        elif args.command == 'lookup':
            limit = args.limit if args.limit is not None else (3 if args.language == 'lb' else 5)
            results = Dictionary().lookup_many(args.query, limit=limit, language=args.language, exact_first=args.limit is None)
            result = several(results if args.full else [compact_lookup(item) for item in results])
        elif args.command == 'forms':
            result = several([compact_forms(item) for item in Dictionary().forms_many(args.query)])
        elif args.command == 'examples':
            result = Dictionary().examples(args.phrase, args.limit)
        elif args.command == 'rules':
            if args.limit < 1:
                raise ValueError('--limit must be at least 1')
            result = OrthographyGuide().search(args.query, args.limit)
            for hit in result.get('hits', []):
                hit.pop('score', None)
        elif args.command == 'rule':
            result = OrthographyGuide().rule(args.section)
        else:
            result = OrthographyGuide().contents(args.chapter)
    except DataError as exc:
        result = {'status': 'unavailable', 'error': str(exc)}
    except (OSError, ValueError) as exc:
        result = {'status': 'invalid_request', 'error': str(exc)}
    if not getattr(args, 'full', False) and not getattr(args, 'tokens', False) and 'source' in result:
        result['source'] = compact_source(result['source'])
    print(render(result))
    return 1 if result.get('status') in {'unavailable', 'invalid_request'} else 0
