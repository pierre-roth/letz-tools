"""Offline lookups in the bundled Lëtzebuerger Online Dictionnaire (LOD).

The data is LOD's own open dataset (CC0), converted without interpretation:
homographs stay separate entries, senses keep their register and examples, and
inflection tables are LOD's tables rather than generated forms. `not_found`
describes a dictionary search; it never proves that a word is wrong.
"""
from __future__ import annotations

import json
import re
import unicodedata
from urllib.parse import quote

from .data import DataError, records, sources

LANGUAGES = ('lb', 'de', 'fr', 'en', 'pt', 'nl')
PERSONS = {'p1': 'ech', 'p2': 'du', 'p3': 'hien/si/hatt', 'p4': 'mir', 'p5': 'dir', 'p6': 'si'}
VARIANT_LISTS = ('variant', 'variants')
SIMPLE_TENSES = ('present', 'pastSimple', 'presentSimple')


def _needle(text):
    """How `text` appears inside the stored JSON, case-folded for a quick scan."""
    return json.dumps(text, ensure_ascii=False)[1:-1].casefold()


def _clean(query):
    """Composed accents and the straight apostrophe LOD uses."""
    return unicodedata.normalize('NFC', query.strip()).replace('’', "'").replace('‘', "'")


def _meanings(entry):
    for structure in entry['structures']:
        for unit in structure['units']:
            for meaning in unit['meanings']:
                yield structure, unit, meaning


def _own_forms(entry):
    """Forms printed in the entry itself: n-rule form, plurals, participles."""
    forms = [entry.get('n_rule_form')]
    for structure in entry['structures']:
        forms += structure.get('past_participle', [])
        for item in structure.get('plural', []):
            forms += [item.get('form'), item.get('n_rule_form')]
    for _, _, meaning in _meanings(entry):
        for item in meaning.get('plural', []):
            forms += [item.get('form'), item.get('n_rule_form')]
    return [f for f in forms if f]


def _cells(node):
    if isinstance(node, dict):
        for value in node.values():
            yield from _cells(value)
    elif node:
        yield node


def _table_forms(record):
    """Single-word forms of a table; compound tenses repeat the participle."""
    table = record['table']
    cells = []
    if record['kind'] == 'verb':
        cells += [table.get('infinitive'), table.get('pastParticiple')]
        for mood in ('indicative', 'conditional', 'imperative'):
            for tense, persons in (table.get(mood) or {}).items():
                if tense in SIMPLE_TENSES:
                    cells += list(_cells(persons))
    else:
        cells += list(_cells(table))
    forms = set()
    for cell in cells:
        for form in str(cell or '').split(' / '):
            form = form.strip().rstrip('!').strip()
            if form and ' ' not in form:
                forms.add(form)
    return forms


def _rank_lb(entry, query, folded):
    lemma = entry['lemma']
    if lemma == query:
        return 0, 'lemma'
    if lemma.casefold() == folded:
        return 1, 'lemma (different capitalisation)'
    if any(form.casefold() == folded for form in _own_forms(entry)):
        return 2, 'inflected form'
    expressions = [e for _, _, m in _meanings(entry) for e in m.get('expression', [])]
    if any(e.casefold() == folded for e in expressions):
        return 3, 'expression'
    word = re.compile(r'(?<!\w)' + re.escape(folded) + r'(?!\w)')
    if any(word.search(e.casefold()) for e in expressions) or (' ' in lemma and word.search(lemma.casefold())):
        return 5, 'expression containing the search term'
    if lemma.casefold().startswith(folded) and len(folded) >= 3:
        return 6, 'lemma beginning with the search term'
    return None


def _rank_translation(entry, language, folded):
    """Best match of a translation term: (sort key, label, ids of the matching senses).

    An exact term beats a term that only contains the search word. Among equals,
    a plain sense comes before an idiom, neutral before marked register, and an
    early sense of an everyday word before a late or marginal one.
    """
    word = re.compile(r'(?<!\w)' + re.escape(folded) + r'(?!\w)')
    best, matched = None, []
    senses = list(_meanings(entry))
    for position, (structure, _, meaning) in enumerate(senses):
        parts = [part for part in meaning.get('translations', {}).get(language, []) if part[0] in 'tc']
        for order, (kind, text, *_) in enumerate(parts):
            value = text.casefold()
            bare = value[3:] if language == 'en' and value.startswith('to ') else value
            if kind == 'c':                         # LOD's note that narrows a translation: «sehr geehrt» under «lieb»
                if not word.search(value):
                    continue
                rank, label = 5, 'note on a translation'
            elif value == folded or bare == folded:
                rank, label = 1, 'translation'
            elif word.search(value):
                rank, label = (3 if len(value.split()) <= 3 else 4), 'translation containing the search term'
            else:
                continue
            marked = bool(meaning.get('register') or structure.get('register'))
            # Position in the entry, eased for entries with many senses: these are the everyday words.
            key = (rank, bool(meaning.get('expression')), marked, position + order - min(len(senses), 20) / 4)
            if meaning['id'] not in matched:
                matched.append(meaning['id'])
            if best is None or key < best[0]:
                best = (key, label)
    return (best[0], best[1], matched) if best else None


def _render_translations(parts):
    rendered = {}
    for kind, text, *extra in parts:
        key = {'t': 'terms', 'c': 'clarifier', 'f': 'function', 'd': 'definition'}.get(kind, kind)
        rendered.setdefault(key, []).append(text + (f' ({extra[0]})' if extra else ''))
    return rendered


def _present(entry, match=None, matched=()):
    """The entry as returned to the assistant: flat senses, typed parts kept."""
    lod_id = entry['id']
    result = {'id': lod_id, 'lemma': entry['lemma'],
              'pos': '; '.join(dict.fromkeys(
                  (s.get('pos') or '?') + (f"+{s['gender']}" if s.get('gender') else '')
                  + (f" ({s['pos_type']})" if s.get('pos_type') else '') for s in entry['structures']))}
    for key in ('ipa', 'n_rule_form', 'trademark'):
        if entry.get(key):
            result[key] = entry[key]
    grammar, meanings = [], []
    for index, structure in enumerate(entry['structures']):
        facts = {k: structure[k] for k in ('pos', 'gender', 'pos_type', 'auxiliary', 'past_participle', 'plural',
                                             'declension', 'scientific_name', 'register', 'see', 'synonyms') if structure.get(k)}
        grammar.append(facts)
        for unit in structure['units']:
            for meaning in unit['meanings']:
                sense = {'id': meaning['id']}
                if meaning['id'] in matched:
                    sense['matches_search'] = True
                if len(entry['structures']) > 1:
                    sense['structure'] = index
                for key in ('number', 'expression', 'register', 'domain', 'declension', 'plural', 'see', 'synonyms'):
                    if meaning.get(key):
                        sense[key] = meaning[key]
                notes = unit.get('grammar', []) + meaning.get('grammar', [])
                if notes:
                    sense['grammar'] = notes
                sense['translations'] = {language: _render_translations(parts)
                                         for language, parts in meaning.get('translations', {}).items()}
                sense['examples'] = meaning.get('examples', [])
                meanings.append(sense)
    result['grammar'] = grammar
    result['meanings'] = meanings
    variants = []
    for box in entry.get('infoboxes', []):
        for group in box.get('lists', []):
            if group.get('type') in VARIANT_LISTS:
                for item in group['items']:
                    variants += [{'relation': group['type'], **link} for link in item.get('links', [])]
    result['variants'] = variants
    result['infoboxes'] = entry.get('infoboxes', [])
    result['synonym_groups'] = entry.get('synonym_groups', [])
    result['other_synonyms'] = entry.get('other_synonyms', [])
    result['categories'] = entry.get('categories', [])
    result['links'] = {'entry': f"https://lod.lu/artikel/{quote(lod_id, safe='')}"}
    if match:
        result['matched_as'] = match
    return result


class Dictionary:
    """Search the bundled LOD entries and their inflection tables."""

    def __init__(self, folder=None):
        self.folder = folder

    def _source(self):
        return {'name': 'Lëtzebuerger Online Dictionnaire (LOD), bundled open data', 'url': 'https://lod.lu/',
                **sources('lod', self.folder)}

    def _by_id(self, ids):
        wanted = set(ids)
        if not wanted:
            return {}
        needles = [f'"id":{json.dumps(i, ensure_ascii=False)}'.casefold() for i in wanted]
        return {e['id']: e for e in records('lod', needles, self.folder) if e['id'] in wanted}

    def _tables(self, ids):
        wanted = set(ids)
        if not wanted:
            return {}
        needles = [f'"id":{json.dumps(i, ensure_ascii=False)}'.casefold() for i in wanted]
        found = {}
        for record in records('lod-tables', needles, self.folder):
            if record['id'] in wanted:
                found.setdefault(record['id'], []).append(record)
        return found

    def _search(self, query, language):
        """Matches as (sort key, label, matching sense ids, entry), best first."""
        folded = query.casefold()
        needle = [_needle(query)]
        ranked = {}
        for entry in records('lod', needle, self.folder):
            if language == 'lb':
                rank = _rank_lb(entry, query, folded)
                if rank:
                    ranked[entry['id']] = ((rank[0],), rank[1], (), entry)
            else:
                rank = _rank_translation(entry, language, folded)
                if rank:
                    ranked[entry['id']] = (*rank, entry)
        if language == 'lb':
            form_ids = {r['id'] for r in records('lod-tables', needle, self.folder)
                        if any(f.casefold() == folded for f in _table_forms(r))}
            missing = {i for i in form_ids if i not in ranked or ranked[i][0][0] > 2}
            for lod_id, entry in self._by_id(missing).items():
                ranked[lod_id] = ((2,), 'inflected form', (), entry)
        return sorted(ranked.values(), key=lambda m: (m[0], len(m[3]['lemma']), m[3]['lemma'].casefold(), m[3]['id']))

    def lookup(self, query, limit=5, language='lb', exact_first=False):
        """Search Luxembourgish or DE/FR/EN/PT/NL translations in the bundled LOD.

        With `exact_first`, a Luxembourgish word that is itself a lemma, a form or
        an expression returns those entries only, not the longer words around it.
        """
        return self._lookup(query, limit, language, exact_first=exact_first)

    def _lookup(self, query, limit, language, *, forms_only=False, exact_first=False):
        if not isinstance(query, str) or not query.strip():
            raise ValueError('Enter a word or expression to look up')
        if language not in LANGUAGES:
            raise ValueError('LOD search language must be lb, de, fr, en, pt or nl')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise ValueError('LOD result limit must be between 1 and 20')
        query = _clean(query)
        result = {'status': 'unavailable', 'query': query, 'language': language, 'entries': []}
        try:
            result['source'] = self._source()
            matches = self._search(query, language)
            exact = [m for m in matches if m[0][0] <= 1]
            if forms_only:
                # The word itself and the entries it is a form of: «hu» is a lemma and a form of «hunn».
                close = [m for m in matches if m[0][0] <= 2]
                result['match_selection'] = 'exact_lemma' if exact else 'inflected_form' if close else 'related_search_results'
                matches = close or matches
            result['total_matches'] = len(matches)
            if exact_first and language == 'lb' and any(m[0][0] <= 3 for m in matches):
                matches = [m for m in matches if m[0][0] <= 3]
            # Every exact Luxembourgish homograph is kept, even beyond the requested limit.
            keep = max(limit, len(exact)) if language == 'lb' else limit
            result['entries'] = [_present(entry, label, matched) for _, label, matched, entry in matches[:keep]]
            result['status'] = 'ok' if result['entries'] else 'not_found'
            if not result['entries']:
                result['note'] = 'No LOD match; this is not proof of a spelling error.'
        except DataError as error:
            result.update(status='unavailable', entries=[], error=str(error))
        return result

    def examples(self, phrase, limit=10):
        """LOD's example sentences that contain a word or phrase, whatever entry they belong to.

        The phrase is matched as written (case ignored, whole words). Each
        sentence comes with the entry and sense it illustrates.
        """
        if not isinstance(phrase, str) or not phrase.strip():
            raise ValueError('Enter a word or phrase to find in the example sentences')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError('The number of examples must be between 1 and 50')
        query = _clean(phrase)
        result = {'status': 'unavailable', 'query': query, 'examples': []}
        pattern = re.compile(r'(?<!\w)' + re.escape(query.casefold()) + r'(?!\w)')
        try:
            result['source'] = self._source()
            found = []
            for entry in records('lod', [_needle(query)], self.folder):
                for _, _, meaning in _meanings(entry):
                    for order, example in enumerate(e for e in meaning.get('examples', []) if pattern.search(e['text'].casefold())):
                        item = {'text': example['text'], 'entry': entry['lemma']}
                        for key in ('register', 'gloss'):
                            if example.get(key):
                                item[key] = example[key]
                        if meaning.get('register'):
                            item['sense_register'] = meaning['register']
                        if meaning.get('expression'):       # the sentence illustrates a fixed expression
                            item['expression'] = meaning['expression']
                            sense = {language: [part[1] for part in parts if part[0] == 't'][:2]
                                     for language, parts in meaning.get('translations', {}).items() if language in ('de', 'fr', 'en')}
                            item['means'] = {language: terms for language, terms in sense.items() if terms}
                        found.append(((order, len(example['text']), entry['lemma'].casefold(), example['text']), item))
        except DataError as error:
            result['error'] = str(error)
            return result
        # One sentence per sense first, short before long, so that the first rows show different uses.
        found.sort(key=lambda pair: pair[0])
        seen, rows = set(), []
        for _, item in found:
            if item['text'] not in seen:
                seen.add(item['text'])
                rows.append(item)
        result.update(status='ok' if rows else 'not_found', total_matches=len(rows), examples=rows[:limit])
        if not rows:
            result['note'] = 'No LOD example sentence has this wording; that is not proof that it is wrong. Try another form of the word.'
        return result

    def forms(self, word_or_id):
        """Return LOD's own tables and noun plurals; no forms are generated.

        An uppercase LOD ID ending in a number selects that entry directly.
        A word prefers exact lemmas, keeping every homograph, then entries
        of which it is an inflected form. Persons p1..p6 follow LOD.
        """
        if not isinstance(word_or_id, str) or not word_or_id.strip():
            raise ValueError('Enter a word or LOD entry ID')
        value = _clean(word_or_id)
        if re.fullmatch(r'[A-Z][A-Z0-9_\-]*[0-9]', value):
            result = {'status': 'unavailable', 'query': value, 'entries': []}
            try:
                result['source'] = self._source()
                found = self._by_id([value])
                result['entries'] = [_present(found[value], 'entry id')] if value in found else []
                result['status'] = 'ok' if result['entries'] else 'not_found'
            except DataError as error:
                result['error'] = str(error)
            if result['status'] == 'not_found':         # «COVID-19» looks like an ID but is a word
                result = self._lookup(value, 5, 'lb', forms_only=True)
        else:
            result = self._lookup(value, 5, 'lb', forms_only=True)
        try:
            tables = self._tables(entry['id'] for entry in result['entries'])
        except DataError as error:
            result.update(status='unavailable', error=str(error), entries=[])
            tables = {}
        for entry in result['entries']:
            own = tables.get(entry['id'], [])
            entry['conjugation'] = [{k: v for k, v in t.items() if k not in ('id', 'kind')} for t in own if t['kind'] == 'verb']
            entry['declension'] = [{k: v for k, v in t.items() if k not in ('id', 'kind')} for t in own if t['kind'] == 'adjective']
            plural = [item for facts in entry['grammar'] for item in facts.get('plural', [])]
            by_form = {}
            for sense in entry['meanings']:                 # LOD gives some plurals per sense
                for item in sense.get('plural', []):
                    key = json.dumps(item, sort_keys=True, ensure_ascii=False)
                    if key not in by_form:
                        by_form[key] = {**item, 'senses': []}
                        plural.append(by_form[key])
                    by_form[key]['senses'].append(sense.get('number') or sense['id'])
            entry['plural'] = plural
            if any(sense.get('declension') for sense in entry['meanings']):
                entry['sense_notes'] = [{'sense': sense.get('number') or sense['id'], 'note': sense['declension']}
                                        for sense in entry['meanings'] if sense.get('declension')]
            entry['has_forms'] = bool(own or entry['plural'] or entry.get('n_rule_form')
                                      or any(facts.get('past_participle') for facts in entry['grammar']))
        result['person_labels'] = PERSONS
        return result
