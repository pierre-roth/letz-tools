"""Luxembourgish news and official texts with their professional French, German and English translations (ZLS)."""
from __future__ import annotations

from .data import DataError, bundled_files, read, sources
from .lod import _candidate, _clean, _other_form, _whole, _words

COLUMNS = ('id', 'source', 'kind', 'date', 'lb', 'fr', 'de', 'en')
LANGUAGES = ('fr', 'de', 'en')


def passages(phrases, language, limit=5, folder=None):
    """The passages whose French, German or English version has a wording, each with its Luxembourgish original."""
    if not phrases or not all(isinstance(phrase, str) and phrase.strip() for phrase in phrases):
        raise ValueError('Enter a word or phrase to find in the translated passages')
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        raise ValueError('The number of examples must be between 1 and 50')
    if language not in LANGUAGES:
        raise ValueError('The translated passages are searched in fr, de or en')
    queries = [_clean(phrase) for phrase in phrases]
    patterns = {query: _whole(query.casefold()) for query in queries}
    other_form = {query: _other_form(query, language, passage=True) or (None, ()) for query in queries}
    rows, near = {query: [] for query in queries}, {query: [] for query in queries}
    try:
        source = sources('translations', folder)
        for path in bundled_files('translations', folder):
            for line in filter(None, read(path).split('\n')):
                row = dict(zip(COLUMNS, line.split('\t')))
                if len(row) != len(COLUMNS):
                    raise DataError('The translated passages are unreadable. Reinstall LëtzTools.')
                as_written = _clean(row[language])
                text = as_written.casefold()
                for query, pattern in patterns.items():
                    test, anchors = other_form[query]
                    found = rows if pattern.search(text) else None
                    if found is None and test and not rows[query] and _candidate(text, anchors) and test(_words(as_written), anywhere=True):
                        found = near
                    if found is not None:
                        origin = ', '.join(part for part in (row['source'], row['kind'], row['date']) if part)
                        # Running text before dictionary sentences, short before long.
                        found[query].append(((row['source'] == 'lod.lu', len(row['lb'])), {'lb': row['lb'], language: row[language], 'from': origin}))
    except DataError as error:
        return [{'status': 'unavailable', 'query': query, 'language': language, 'examples': [], 'error': str(error)} for query in queries]
    results = []
    for query in queries:
        exact = len(rows[query])
        found = sorted(rows[query] or near[query], key=lambda pair: pair[0])
        result = {'status': 'ok' if found else 'not_found', 'query': query, 'language': language, 'total_matches': exact,
                  'examples': [row for _, row in found[:limit]], 'source': dict(source)}
        if found and not exact:
            result['not_as_typed'] = f'Not found as typed; {len(found)} with the same words in another form.'
        elif not found:
            result['note'] = 'No translated passage has this wording. `lookup --language` searches the dictionary.'
        results.append(result)
    return results
