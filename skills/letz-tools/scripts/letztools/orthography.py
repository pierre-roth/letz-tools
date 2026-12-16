"""Search and read the official orthography guide. No network access.

The text of «D’Lëtzebuerger Orthografie» was extracted from the publisher's
PDF, keeping its wording and line breaks; results give printed and physical
page numbers and link to the page of the official PDF. The same text is in
`references/orthography/` as one Markdown file per chapter.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata

from .data import DATA, DataError, bundled_files, read

EXTRACTION_WARNING = ('Text extracted from the PDF: wording and line breaks are the book\'s, a hyphen at a line end '
                      'is layout, and tables or emphasis may need checking on the linked page.')
SECTION = r'(?:10|[1-9])(?:\.\d+){0,4}'
FIELDS = ('section', 'heading', 'text', 'pdf_page', 'printed_page', 'pdf_page_end', 'printed_page_end',
          'source_url', 'cross_references')


def _fold(text):
    text = unicodedata.normalize('NFKD', text.casefold().replace('’', "'"))
    return ''.join(c for c in text if not unicodedata.combining(c))


def _tokens(text):
    # Join layout hyphenation for searching only; returned source text is unchanged.
    words = re.findall(r'[\w]+', _fold(re.sub(r'(\w)-\s*\n(\w)', r'\1\2', text)))
    return ['fakultativ' if word in {'fakultativen', 'fakultative', 'optional'} else word for word in words]


def _space(text):
    return re.sub(r'\s+', ' ', text).strip()


def _fold_with_map(text):
    """`_fold(text)` and, for each of its characters, the index in `text` it came from («ß» folds to two)."""
    pieces = [_fold(char) for char in text]
    return ''.join(pieces), [index for index, piece in enumerate(pieces) for _ in piece]
ENDINGS = ('n', 'e', 'en', 'er')         # what a plural or the n-rule adds


class OrthographyGuide:
    def __init__(self, path=None):
        self.path = path
        self._sections = None
        self._source_info = {}
        self._warnings = []

    def _source(self):
        return dict(self._source_info)

    def _load(self):
        if self._sections is not None:
            return
        # The bundled file is checked for completeness; an explicit path is read as given.
        path = self.path if self.path is not None else bundled_files('guide')[0]
        try:
            bundle = json.loads(read(path))
            sections = bundle['sections']
            source = bundle.get('source', {})
            if not sections or not isinstance(source, dict) or any(
                    not isinstance(s[field], list if field == 'cross_references' else int if 'page' in field else str)
                    for s in sections for field in FIELDS):
                raise ValueError('unexpected guide data')
        except (ValueError, KeyError, TypeError, AttributeError):
            raise DataError('The orthography guide data is missing or unreadable. Reinstall LëtzTools.') from None
        self._sections = sections
        self._source_info = source

    def _unavailable(self, error):
        return {'status': 'unavailable', 'warnings': [str(error)],
                'source_url': 'https://zls.gouvernement.lu/lb/orthographe.html'}

    def search(self, query, limit=4):
        query = str(query).strip()
        if not query or len(query) > 1000:
            return {'status': 'invalid_request', 'hits': [], 'warnings': ['Use a short orthography question or keywords.']}
        try:
            try:
                limit = max(1, min(int(limit), 5))
            except (TypeError, ValueError):
                return {'status': 'invalid_request', 'hits': [], 'warnings': ['The result limit must be a number.']}
            self._load()
        except DataError as error:
            return self._unavailable(error)
        stopwords = {'the','a','an','and','of','in','de','den','der','dei','d','e','en','eng','vun','fir','mat','ass','ginn','gett'}
        search_query = re.sub(r'\beifeler\s+(?:regel|rule)\b', 'n-Reegel', _fold(query))
        search_query = re.sub(r'\bn[ -]+(?:rule|regel)\b', 'n-Reegel', search_query)
        terms = set(_tokens(search_query)) - stopwords
        if not terms:
            terms = set(_tokens(query))
        sections = self._sections or []
        headings = {s['section']: s['heading'] for s in sections}
        contexts = {}
        for s in sections:
            parts = s['section'].split('.')
            contexts[s['section']] = ' / '.join(headings.get('.'.join(parts[:i]), '') for i in range(1, len(parts) + 1))
        documents = [set(_tokens(contexts[s['section']] + '\n' + s['text'])) for s in sections]
        frequency = {term: sum(term in doc for doc in documents) for term in terms}
        asked = query.removeprefix('§').replace(' ', '').rstrip('.')
        numbered = {asked} if re.fullmatch(SECTION, asked) else set()
        if numbered & {s['section'] for s in sections}:
            ranked, endings = [(1000.0, s) for s in sections if s['section'] in numbered], []
        else:
            ranked, endings = [], []
            for section, words in zip(sections, documents):
                if not section['text'].strip():
                    continue
                matches = terms & words
                title_terms = set(_tokens(contexts[section['section']]))
                # A compound may be split in a heading: «Groussschreiwung» ~ «Grouss- a Klengschreiwung».
                partial = {t for t in terms - matches if len(t) >= 8 and any(len(w) >= 5 and w in t for w in title_terms)}
                if not matches and not partial:
                    # Below those that have the word itself: those with its plural or n-form. «Uried» also finds «Urieden».
                    near = {t for t in terms for w in words if min(len(w), len(t)) >= 5
                            and (w.removeprefix(t) in ENDINGS or t.removeprefix(w) in ENDINGS)}
                    if near:
                        endings.append((len(near) / len(terms), section))
                    continue
                score = sum(math.log(1 + len(sections) / (1 + frequency[t])) * (3 if t in title_terms else 1) for t in matches)
                score += sum(math.log(1 + len(sections)) for _ in partial)
                score *= (len(matches) + len(partial)) / max(1, len(terms))
                phrase = ' '.join(_tokens(search_query))
                if phrase and phrase in ' '.join(_tokens(contexts[section['section']])):
                    score += 10
                ranked.append((score, section))
            endings.sort(key=lambda pair: -pair[0])
        ranked.sort(key=lambda pair: -pair[0])
        ranked += endings
        hits = []
        for score, section in ranked[:limit]:
            hit = dict(section)
            text = _space(section['text'])
            if score >= 1000:
                positions = [0]
            else:
                folded, index_map = _fold_with_map(text)
                positions = [index_map[pos] for term in terms if (pos := folded.find(term)) >= 0]
            start = max(0, min(positions, default=0) - 160)
            hit['excerpt'] = ('…' if start else '') + text[start:start + 900] + ('…' if len(text) > start + 900 else '')
            if not text:
                hit['excerpt'] = 'A heading without text of its own; `contents ' + section['section'] + '` lists its sections.'
            hit.pop('text')
            hits.append(hit)
        return {'status': 'ok' if hits else 'no_matches', 'source': self._source(),
                'query': query, 'hits': hits, 'warnings': self._warnings + [EXTRACTION_WARNING]}

    def rule(self, section):
        section = str(section).strip().removeprefix('§').strip().rstrip('.')
        section = section.replace(' ', '')
        if not re.fullmatch(SECTION, section):
            return {'status': 'invalid_request', 'warnings': ['Use a printed guide section, for example 6.1.1 or 6.2.1.']}
        try:
            self._load()
        except DataError as error:
            return self._unavailable(error)
        selected = [s for s in self._sections or [] if s['section'] == section or s['section'].startswith(section + '.')]
        if not selected or selected[0]['section'] != section:
            return {'status': 'not_found', 'section': section, 'source': self._source(), 'warnings': ['This section is not present in the verified edition.']}
        result = dict(selected[0])
        result['text'] = '\n\n'.join((s['section'] + ' ' + s['heading'] + '\n' + s['text']).rstrip() for s in selected)
        result['pdf_page_end'] = max(s['pdf_page_end'] for s in selected)
        result['printed_page_end'] = max(s['printed_page_end'] for s in selected)
        result['subsections'] = [s['section'] for s in selected[1:]]
        result['cross_references'] = sorted({ref for s in selected for ref in s['cross_references']})
        return {'status': 'ok', **result, 'source': self._source(), 'warnings': self._warnings + [EXTRACTION_WARNING]}

    def contents(self, chapter=None):
        """Section numbers and headings, for the whole guide or below one section."""
        given = '' if chapter is None else str(chapter).strip()
        prefix = given.removeprefix('§').replace(' ', '').rstrip('.')
        if given and not re.fullmatch(SECTION, prefix):
            return {'status': 'invalid_request', 'warnings': ['Use a chapter or section number, for example 6 or 6.1.']}
        try:
            self._load()
        except DataError as error:
            return self._unavailable(error)
        listed = [s for s in self._sections or [] if not prefix or s['section'] == prefix or s['section'].startswith(prefix + '.')]
        if not listed:
            return {'status': 'not_found', 'section': prefix, 'source': self._source()}
        if not prefix:                                  # the whole book: chapters and their first level
            listed = [s for s in listed if s['section'].count('.') <= 1]
        return {'status': 'ok', 'sections': [f"{s['section']} {s['heading']} (p. {s['printed_page']})" for s in listed],
                'note': 'Read a section with `rule NUMBER`; `contents NUMBER` lists everything below it.',
                'source': self._source()}

    get_rule = rule
