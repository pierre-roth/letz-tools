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
from .passages import LANGUAGES as PASSAGE_LANGUAGES, passages
from .spelling import Spellchecker, word_list

MAX_MEANINGS, MAX_EXAMPLES, MAX_BOX_ITEMS, MAX_FINDINGS = 6, 2, 8, 200
ROW_WIDTH = 320                             # one finding, example or table row per line
COMPACT_LANGUAGES = ('de', 'fr', 'en')      # shown for a Luxembourgish search; --full adds pt and nl
BRIEF_FROM = 6                              # so many words in one call are answered in short rows
WHOLE_ROWS = (('p1', 'p2', 'p3', 'p4', 'p5', 'p6'), ('nominative', 'accusative', 'dative', 'genitive'))
MAX_OUTPUT = 30_000                         # characters; hosts cut longer tool output in the middle
CHECK_SCOPE = ('Marks unknown forms and some final-n slips; a mark can be wrong. Grammar, word choice, most capitals '
               'and punctuation are not checked: no findings does not mean correct.')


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
        # Show the matching expression or translation even when it is a late sense.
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
            if box.get('notes'):                    # LOD's data gives its general remarks as a bare code; --full has them
                box['notes'] = [note for note in box['notes'] if note.get('text')]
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


def brief_lookup(result):
    """Each entry in a few lines, for many words in one call: its forms, and each sense with LOD's first example after a bar."""
    language = result.get('language', 'lb')
    languages = COMPACT_LANGUAGES if language == 'lb' else tuple(dict.fromkeys((language,) + COMPACT_LANGUAGES))[:3]
    rows = []
    for entry in result.get('entries', []):
        facts, senses = entry.get('grammar', []), entry.get('meanings', [])
        senses = [m for m in senses if m.get('matches_search')] + [m for m in senses if not m.get('matches_search')]
        number = lambda group: [item['form'] + ' (rare)' * bool(item.get('rare')) if item.get('form') else item.get('note', '')
                                for item in group.get('plural', [])] + group.get('declension', [])
        own_plurals = len({tuple(number(sense)) for sense in senses}) > 1                  # «Euro», the currency, and «Euroen», the coins
        plurals = [form for group in facts + ([] if own_plurals else senses) for form in number(group)]
        row = {'lemma': entry['lemma'], 'pos': entry['pos'], 'matched_as': entry.get('matched_as') if entry.get('matched_as') != 'lemma' else None, 'n_rule_form': entry.get('n_rule_form'),
               'plural': list(dict.fromkeys(plurals)),
               'past_participle': list(dict.fromkeys(form for fact in facts for form in fact.get('past_participle', []))),
               'auxiliary': list(dict.fromkeys(verb for fact in facts for verb in fact.get('auxiliary', []))),
               'register': list(dict.fromkeys(label for fact in facts for label in fact.get('register', []))),
               'variants': list(dict.fromkeys(item['lemma'] for item in entry.get('variants', []) if item.get('lemma'))),
               'see': list(dict.fromkeys(link['lemma'] for fact in facts for link in fact.get('see', []) if link.get('lemma')))}
        lines = []
        for sense in senses[:MAX_MEANINGS]:
            # LOD explains some words instead of translating them: «Septième» is «year seven of the school system».
            terms = [f"{key} {', '.join(said)}" + (f" ({', '.join(item['clarifier'])})" if item.get('clarifier') and said is not item['clarifier'] else '')
                     for key in languages if (item := sense.get('translations', {}).get(key))
                     and (said := item.get('terms') or item.get('definition') or item.get('function') or item.get('clarifier'))]
            head = [sense['number'] + '.' if sense.get('number') else '', '[' + ', '.join(sense['register']) + ']' if sense.get('register') else '',
                    '(' + ', '.join(sense['grammar']) + ')' if sense.get('grammar') else '',
                    '(plural: ' + ', '.join(number(sense)) + ')' if own_plurals and number(sense) else '',
                    '«' + ' / '.join(sense['expression']) + '»:' if sense.get('expression') else '',
                    '; '.join(terms) or ', '.join('see ' + link['lemma'] for link in sense.get('see', []) if link.get('lemma'))]
            lines.append(' '.join(filter(None, head)) + (' | ' + sense['examples'][0]['text'] if sense.get('examples') else ''))
        row = {key: value for key, value in row.items() if value}
        row['senses'] = lines
        more = {'senses_total': len(senses)} if len(senses) > len(lines) else {}
        rows.append({**row, **more} if lines or 'see' in row else {**row, 'note': 'LOD lists the word without a sense.'})
    result = dict(result, entries=rows, source=compact_source(result.get('source')))
    if rows:
        result['view'] = 'short rows; look a word up on its own, or with --full, for everything LOD has'
    return result


def add_not_found_facts(results):
    """For a word LOD has no entry for: whether the spellchecker knows it, and the entries that give it as a translation."""
    missing = [result['query'] for result in results if result.get('status') == 'not_found' and result.get('language', 'lb') == 'lb']
    pointers = Dictionary().as_translation(missing)
    for result in results:
        if result.get('query') in pointers and result.get('status') == 'not_found':
            if not any(char.isspace() or char in "-'" for char in result['query']):
                result['spellchecker_accepts'] = word_list().accepts(result['query'])
            if pointers[result['query']]:
                result['is_a_translation_of'] = pointers[result['query']]
    return results


def on_one_line(node):
    """The six persons or the four cases of a table as one line, in LOD's order."""
    if isinstance(node, dict):
        if tuple(node) in WHOLE_ROWS and all(isinstance(value, str) for value in node.values()):
            return ', '.join(node.values())
        return {key: on_one_line(value) for key, value in node.items()}
    return [on_one_line(item) for item in node] if isinstance(node, list) else node


def brief_forms(result):
    for entry in result.get('entries', []):
        for key in ('conjugation', 'declension'):
            if entry.get(key):
                entry[key] = on_one_line(entry[key])
        for key in ('ipa', 'links'):
            entry.pop(key, None)
    if result.get('entries'):
        result.pop('person_labels', None)
        result['view'] = 'a row of six is ech, du, hien/si/hatt, mir, dir, si; a row of four is nominative, accusative, dative, genitive'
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


def several(results, budget=MAX_OUTPUT):
    """One query keeps its own result; several come back as a list under one source line.

    Answers that would not fit in `budget` characters are left out whole and
    named, so that a host's output limit never cuts one in the middle.
    """
    if len(results) == 1:
        return results[0]
    source = next((compact_source(r['source']) for r in results if 'source' in r), None)
    view = next((r['view'] for r in results if 'view' in r), None)
    for result in results:
        result.pop('source', None)
        result.pop('view', None)
    failed = [r for r in results if r.get('status') == 'unavailable']
    used, shown = 0, 0
    for result in results:
        used += len(render(result, depth=2)) + 8
        if budget and used > budget and shown:
            break
        shown += 1
    invalid = all(r.get('status') == 'invalid_request' for r in results)
    return {'status': 'unavailable' if failed else 'invalid_request' if invalid else 'ok', 'results': results[:shown],
            **({'not_shown': [r.get('query') for r in results[shown:]], 'note': 'These did not fit; ask for them again.'} if shown < len(results) else {}),
            **({'source': source} if source else {}), **({'view': view} if view else {}),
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


def plain_rule(rule):
    """A section as the book prints it (its subsections included), with the page after the heading."""
    head, text = f"{rule['section']} {rule['heading']}", (rule.get('text') or '').strip()
    return f"{head} (S. {rule['printed_page']})\n" + text.removeprefix(head).strip()


def parser():
    root = argparse.ArgumentParser(description='LëtzTools: the official Luxembourgish orthography guide, dictionary and spellchecker data, offline. JSON output.')
    commands = root.add_subparsers(dest='command', required=True)
    check = commands.add_parser('check', help='Check spelling and the n-rule offline, optionally with editorial guidance',
                                description='Offline check using spellchecker.lu data, word by word: forms missing from the official word list, and a final n that '
                                            'does not fit the next word. Marks can be wrong and mistakes can pass: no findings does not mean a correct text.')
    source = check.add_mutually_exclusive_group()
    source.add_argument('words', nargs='*', default=[], metavar='TEXT', help='the text itself, for a phrase or a few words')
    source.add_argument('--text', help='the same as TEXT')
    source.add_argument('--file', help='UTF-8 text file; use - for stdin')
    check.add_argument('--review', action='store_true',
                       help='protect addresses and inline code, explain n-rule exceptions and check date articles')
    check.add_argument('--offsets', action='store_true', help='add start and end of each finding (code points, end exclusive)')
    check.add_argument('--tokens', action='store_true', help='include every token and its metadata')
    check.add_argument('--max-findings', '--limit', dest='max_findings', type=int, default=MAX_FINDINGS, help=f'findings to list (default {MAX_FINDINGS})')
    lookup = commands.add_parser('lookup', help='LOD: meanings, translations, examples, gender, plural, register, variants')
    lookup.add_argument('query', nargs='+', help='one or more words or quoted expressions')
    lookup.add_argument('--language', choices=LANGUAGES, default='lb', help='start from a word in this language instead')
    lookup.add_argument('--limit', type=int, help='entries per word (default 3, or 5 from another language); more also lists related entries')
    view = lookup.add_mutually_exclusive_group()
    view.add_argument('--brief', action='store_true', help=f'short rows (automatic from {BRIEF_FROM} words)')
    view.add_argument('--full', action='store_true', help='every sense, example, language and note')
    forms = commands.add_parser('forms', help='LOD: conjugation, declension and plurals')
    forms.add_argument('query', nargs='+', help='one or more words')
    forms.add_argument('--brief', action='store_true', help=f'each table row on one line (automatic from {BRIEF_FROM} words)')
    examples = commands.add_parser('examples', help='Sentences with a word or phrase, from LOD or from professionally translated texts')
    examples.add_argument('phrase', nargs='+', help='one or more words or quoted phrases, each searched on its own')
    examples.add_argument('--language', choices=PASSAGE_LANGUAGES,
                          help='the phrase is in this language: show how translated news and official texts say it in Luxembourgish')
    examples.add_argument('--brief', action='store_true', help='default to three examples, keeping their source and wording')
    examples.add_argument('--limit', type=int, help='sentences per phrase (default 10, or 5 with --language)')
    rules = commands.add_parser('rules', help='Search the official orthography guide (Luxembourgish terms work best)')
    rules.add_argument('query', nargs='+')
    rules.add_argument('--limit', type=int, default=4, help='sections to return (default 4, at most 5)')
    rule = commands.add_parser('rule', help='Read numbered sections of the official orthography guide')
    rule.add_argument('section', nargs='+', help='for example 6.2.1')
    rule.add_argument('--text', action='store_true', help='plain text instead of JSON')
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
            if args.text is None and args.file is None and not args.words:
                raise ValueError('Give the text: --file draft.txt, --file - for stdin, or the text itself')
            text = args.text if args.text is not None else read_text(args.file) if args.file is not None else ' '.join(args.words)
            result = limit_findings(Spellchecker().check(text, include_tokens=args.tokens, review=args.review), args.max_findings)
            if result.get('status') == 'ok':
                scope = ('Editorial review. Tokens are raw. Verify suggestions in context. ' if args.review else '') + CHECK_SCOPE
                result = {'status': 'ok', 'scope': scope, **result}
            if not args.offsets:
                for finding in result['findings']:
                    del finding['start'], finding['end']
        elif args.command == 'lookup':
            limit = args.limit if args.limit is not None else (3 if args.language == 'lb' else 5)
            results = Dictionary().lookup_many(args.query, limit=limit, language=args.language, exact_first=args.limit is None)
            results = add_not_found_facts(results)
            short = args.brief or (len(args.query) >= BRIEF_FROM and not args.full)
            result = several([brief_lookup(item) if short else item if args.full else compact_lookup(item) for item in results],
                             None if args.full else MAX_OUTPUT)
        elif args.command == 'forms':
            results = [compact_forms(item) for item in Dictionary().forms_many(args.query)]
            result = several([brief_forms(item) for item in results] if args.brief or len(args.query) >= BRIEF_FROM else results)
        elif args.command == 'examples':
            if args.brief and args.limit is None:
                args.limit = 3
            if args.language:
                result = several(passages(args.phrase, args.language, 5 if args.limit is None else args.limit))
            else:
                result = several(Dictionary().examples_many(args.phrase, 10 if args.limit is None else args.limit))
        elif args.command == 'rules':
            if args.limit < 1:
                raise ValueError('--limit must be at least 1')
            result = OrthographyGuide().search(' '.join(args.query), args.limit)
            for hit in result.get('hits', []):
                hit.pop('score', None)
        elif args.command == 'rule':
            found = [OrthographyGuide().rule(section) for section in args.section]
            if args.text and all(item.get('status') == 'ok' for item in found):
                print('\n\n'.join(map(plain_rule, found)))
                return 0
            result = several(found, None)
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
