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


# Regular plurals of nouns, as (ending, singular). German nouns only, by their capital: «kann» is no form of «Kanne».
# Dutch only after two consonants, where the spelling stays the same: «contracten», not «zaken».
PLURALS = {'fr': ((r's$', ''), (r'(?<=eau|.eu)x$', ''), (r'(?<!e)aux$', 'al')), 'en': ((r'(?<!s)s$', ''), (r'ies$', 'y'), (r'(?<=s|x|z)es$', ''), (r'(?<=ch|sh)es$', '')),
           'de': ((r'en$', ''), (r'[ens]$', ''), (r'innen$', 'in'), (r'(?<=t)en$', 'o')),
           'pt': ((r's$', ''), (r'ões$', 'ão'), (r'(?<=r|z)es$', ''), (r'ais$', 'al'), (r'ns$', 'm')),
           'nl': ((r'(?<=[^\Waeiouy]{2})en$', ''), (r'(?<=[^\Waeiouys]{2})s$', ''))}
IRREGULAR = {'fr': {'baux': 'bail', 'travaux': 'travail', 'vitraux': 'vitrail', 'coraux': 'corail'},
             # Avoid guessing that every -er is a plural (Halter), or stripping arbitrary umlauts.
             'de': {'kinder': 'kind', 'bücher': 'buch', 'häuser': 'haus', 'wörter': 'wort',
                    'anträge': 'antrag', 'verträge': 'vertrag', 'beiträge': 'beitrag', 'beträge': 'betrag',
                    'aufträge': 'auftrag', 'vorschläge': 'vorschlag', 'pläne': 'plan', 'ämter': 'amt',
                    'städte': 'stadt', 'länder': 'land', 'plätze': 'platz', 'fälle': 'fall', 'züge': 'zug',
                    'ärzte': 'arzt', 'räume': 'raum', 'schränke': 'schrank'},
             'en': {'children': 'child', 'women': 'woman', 'men': 'man', 'feet': 'foot', 'teeth': 'tooth',
                    'lives': 'life', 'theses': 'thesis', 'crises': 'crisis', 'analyses': 'analysis'}}


def _needle(text):
    """How `text` appears inside the stored JSON, case-folded for a quick scan."""
    return json.dumps(text, ensure_ascii=False)[1:-1].casefold()


def _whole(folded):
    return re.compile(r'(?<!\w)' + re.escape(folded) + r'(?!\w)')


def _singulars(word, language):
    """The word, and what it can be the plural of. Short words are left alone: «peux» is no form of «peu»."""
    found = {word.casefold()}
    if language == 'de' and not word[:1].isupper():
        return found
    if word.casefold() in IRREGULAR.get(language, ()):
        found.add(IRREGULAR[language][word.casefold()])
    elif len(word) >= 5:
        found |= {re.sub(ending, singular, word.casefold()) for ending, singular in PLURALS.get(language, ())}
    return found


def _words(text):
    """The words of a text; punctuation counts as one, so that «3-5» is not «3.5»."""
    return re.findall(r"\w+(?:-\w+)*|[^\w\s']", text)


def _other_form(query, language, *, passage=False):
    """For a term: a test whether a list of words has it with nouns in the other number, and what each such text contains."""
    wanted = _words(query)
    if not wanted or not all(word.replace('-', '').isalpha() for word in wanted):
        return None
    known = [_singulars(word, language) for word in wanted]

    def same(index, word):
        if language == 'de' and word[0].isupper() != wanted[index][0].isupper():
            return word.casefold() == wanted[index].casefold()
        # Only parallel examples expand a phrase to the plural («pompes à chaleur»).
        # In a dictionary that can replace an idiom with another («in place» vs «in places»).
        return word.casefold() in known[index] or (passage and len(wanted) > 1 and wanted[index].casefold() in _singulars(word, language))

    def test(words, anywhere=False):
        starts = range(len(words) - len(wanted) + 1) if anywhere else [0] if len(words) == len(wanted) else []
        return any(all(same(index, words[start + index]) for index in range(len(wanted))) for start in starts)

    # Search one anchor word, including alternatives with umlaut changes.
    # A plural in running text may also change the last letters of the singular.
    key = max(range(len(wanted)), key=lambda i: len(wanted[i]))
    anchors = known[key].copy()
    if passage and len(wanted) > 1:
        word = wanted[key].casefold()
        anchors.update(p for p, s in IRREGULAR.get(language, {}).items() if s == word)
        anchors.add(word[:-3] or word[0])
    return test, tuple(sorted(anchors))


def _candidate(text, anchors):
    return any(anchor in text for anchor in anchors)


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
            # As printed, and without what stands in brackets: «stinn (mech)», «versoff(en)».
            for form in (form, re.sub(r'\s*\([^)]*\)', '', form)):
                form = form.strip().rstrip('!').strip()
                if form and ' ' not in form:
                    forms.add(form)
    return forms


def _rank_lb(entry, query, folded):
    lemma = entry['lemma']
    if lemma == query:
        return (0,), 'lemma', ()
    if lemma.casefold() == folded:
        return (1,), 'lemma (different capitalisation)', ()
    if any(form.casefold() == folded for form in _own_forms(entry)):
        return (2,), 'inflected form', ()
    expressions = [(m['id'], e.casefold()) for _, _, m in _meanings(entry) for e in m.get('expression', [])]
    exact = {mid for mid, value in expressions if value == folded}
    if exact:
        return (3,), 'expression', exact
    word = _whole(folded)
    related = {mid for mid, value in expressions if word.search(value)}
    if related or (' ' in lemma and word.search(lemma.casefold())):
        return (5,), 'expression containing the search term', related
    if lemma.casefold().startswith(folded) and len(folded) >= 3:
        return (6,), 'lemma beginning with the search term', ()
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
            if best is None or rank < best[0][0]:
                matched = []
            if best and rank > best[0][0]:
                continue
            if meaning['id'] not in matched:
                matched.append(meaning['id'])
            if best is None or key < best[0]:
                best = (key, label)
    return (best[0], best[1], matched) if best else None


def _rank_other_form(entry, language, test, anchors, literal):
    """Like `_rank_translation`, for a term LOD has in the other number: «factures», «jours fériés»."""
    best, matched = None, []
    for position, (structure, _, meaning) in enumerate(_meanings(entry)):
        for part in meaning.get('translations', {}).get(language, []):
            # LOD brackets what can be left out: «demande (d'emploi)».
            if part[0] != 't' or not _candidate(part[1].casefold(), anchors):
                continue
            # A literal substring like «in charge» in «in charge (of)» is already
            # ranked. Only promote this term when another form supplies new evidence.
            if literal.search(part[1].casefold()):
                continue
            expanded = re.sub(r'[()]', '', part[1])
            if not test(_words(expanded)) and not test(_words(re.sub(r'\([^)]*\)', ' ', part[1]))):
                continue
            marked = bool(meaning.get('register') or structure.get('register'))
            key = (2, bool(meaning.get('expression')), marked, position)
            if meaning['id'] not in matched:
                matched.append(meaning['id'])
            if best is None or key < best[0]:
                best = (key, f'translation in another form: {part[1]}')
    return (*best, matched) if best else None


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

    def _search(self, queries, language):
        """For each query its matches as (sort key, label, matching sense ids, entry), best first.

        The queries share one pass over the bundled files.
        """
        folded = {query: query.casefold() for query in queries}
        if not folded:
            return {}
        needles = list({_needle(query) for query in folded})
        ranked = {query: {} for query in folded}
        for entry in records('lod', needles, self.folder):
            for query, found in ranked.items():
                rank = (_rank_lb(entry, query, folded[query]) if language == 'lb'
                        else _rank_translation(entry, language, folded[query]))
                if rank:
                    found[entry['id']] = (*rank, entry)
        if language == 'lb':
            form_of = {query: set() for query in folded}
            for record in records('lod-tables', needles, self.folder):
                forms = {form.casefold() for form in _table_forms(record)}
                for query, ids in form_of.items():
                    known = ranked[query].get(record['id'])
                    if folded[query] in forms and (known is None or known[0][0] > 2):
                        ids.add(record['id'])
            entries = self._by_id(lod_id for ids in form_of.values() for lod_id in ids)
            for query, ids in form_of.items():
                for lod_id in ids & entries.keys():
                    ranked[query][lod_id] = ((2,), 'inflected form', (), entries[lod_id])
        else:
            # A phrase or a clarifying note is weaker than a whole term in another number.
            tests = {}
            for query, found in ranked.items():
                if not any(key[0] == 1 for key, *_ in found.values()):
                    alternative = _other_form(query, language)
                    if alternative:
                        tests[query] = (*alternative, _whole(folded[query]))
            anchors = {anchor for _, choices, _ in tests.values() for anchor in choices}
            filters = [_needle(anchor) for anchor in anchors]
            for entry in records('lod', filters, self.folder) if tests else ():
                for query, alternative in tests.items():
                    rank = _rank_other_form(entry, language, *alternative)
                    if rank:
                        ranked[query][entry['id']] = (*rank, entry)
        # Homographs: the entry with more senses first («kréien», to get, before «kréien», to crow).
        return {query: sorted(found.values(), key=lambda m: (m[0], len(m[3]['lemma']), m[3]['lemma'].casefold(),
                                                             -sum(1 for _ in _meanings(m[3])), m[3]['id']))
                for query, found in ranked.items()}

    @staticmethod
    def _result(query, matches, source, limit, language, *, forms_only=False, exact_first=False):
        result = {'status': 'ok', 'query': query, 'language': language, 'entries': [], 'source': dict(source)}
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
        if not result['entries']:
            result.update(status='not_found', note='No LOD match; this is not proof of a spelling error.' if language == 'lb' else
                          'LOD has no translation with this wording. Try a synonym, the main word alone, or another language.')
        return result

    def lookup(self, query, limit=5, language='lb', exact_first=False):
        """Search Luxembourgish or DE/FR/EN/PT/NL translations in the bundled LOD.

        With `exact_first`, a Luxembourgish word that is itself a lemma, a form or
        an expression returns those entries only, not the longer words around it.
        """
        return self.lookup_many([query], limit, language, exact_first)[0]

    def lookup_many(self, queries, limit=5, language='lb', exact_first=False):
        """`lookup` for several queries, reading the bundled files once."""
        queries = list(queries)
        if not all(isinstance(query, str) and query.strip() for query in queries):
            raise ValueError('Enter a word or expression to look up')
        if language not in LANGUAGES:
            raise ValueError('LOD search language must be lb, de, fr, en, pt or nl')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise ValueError('LOD result limit must be between 1 and 20')
        queries = [_clean(query) for query in queries]
        try:
            source = self._source()
            found = self._search(queries, language)
        except DataError as error:
            return [{'status': 'unavailable', 'query': query, 'language': language, 'entries': [], 'error': str(error)}
                    for query in queries]
        return [self._result(query, found[query], source, limit, language, exact_first=exact_first) for query in queries]

    def as_translation(self, queries, languages=('de', 'fr', 'en')):
        """For each query, the entries that give it as a translation: «Gefühl», looked up as Luxembourgish, leads to «Gefill»."""
        folded = {query: query.casefold() for query in queries}
        hits = {query: {} for query in folded}
        for entry in records('lod', list({_needle(query) for query in folded}), self.folder) if folded else ():
            for _, _, meaning in _meanings(entry):
                for language in languages:
                    terms = {part[1].casefold().removeprefix('to ' if language == 'en' else '\n')
                             for part in meaning.get('translations', {}).get(language, []) if part[0] == 't'}
                    for query, value in folded.items():
                        if (value.removeprefix('to ') if language == 'en' else value) in terms and entry['lemma'] not in hits[query].setdefault(language, []):
                            hits[query][language].append(entry['lemma'])
        return {query: {language: lemmas[:6] for language, lemmas in found.items() if lemmas} for query, found in hits.items()}

    def examples(self, phrase, limit=10):
        """LOD's example sentences that contain a word or phrase, whatever entry they belong to."""
        return self.examples_many([phrase], limit)[0]

    def examples_many(self, phrases, limit=10):
        """`examples` for several phrases, reading the bundled files once.

        A phrase is matched as written (case ignored, whole words). Where that
        leaves room, a single word is completed with sentences that have another
        form of it, and a phrase that is not found with sentences that have all
        its words near each other: «eis duzen» is «duzen eis» there.
        """
        phrases = list(phrases)
        if not phrases or not all(isinstance(phrase, str) and phrase.strip() for phrase in phrases):
            raise ValueError('Enter a word or phrase to find in the example sentences')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError('The number of examples must be between 1 and 50')
        queries = list(dict.fromkeys(_clean(phrase) for phrase in phrases))
        try:
            source = self._source()
            entries = list(records('lod', [_needle(query) for query in queries], self.folder))
            results = {query: self._sentences(query, entries, source, limit) for query in queries}
            self._other_forms({query: result for query, result in results.items()
                               if not re.search(r'\s', query) and result['total_matches'] < limit}, limit)
            for query, result in results.items():
                if result['total_matches'] == 0 and re.search(r'\s', query):
                    self._any_order(query, result, limit)
        except DataError as error:
            return [{'status': 'unavailable', 'query': _clean(phrase), 'examples': [], 'error': str(error)} for phrase in phrases]
        for result in results.values():
            if not result['examples']:
                result.update(status='not_found', note='No LOD example sentence has this wording; that is not proof that it is wrong.')
        return [dict(results[_clean(phrase)]) for phrase in phrases]

    @staticmethod
    def _matching(patterns, entries, fold=str.casefold):
        """The sentences that match every pattern, with the first match. One sentence per sense first, short before long."""
        found = []
        for entry in entries:
            for _, _, meaning in _meanings(entry):
                order = 0
                for example in meaning.get('examples', []):
                    matches = [pattern.search(fold(example['text'])) for pattern in patterns]
                    if not all(matches):
                        continue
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
                    found.append(((order, len(example['text']), entry['lemma'].casefold(), example['text']), item, matches[0].group(0)))
                    order += 1
        found.sort(key=lambda row: row[0])
        rows = {}
        for _, item, word in found:
            rows.setdefault(item['text'], (item, word))         # a sentence printed in several entries counts once, at its first place
        return list(rows.values())

    def _sentences(self, query, entries, source, limit):
        rows = self._matching([_whole(query.casefold())], entries)
        return {'status': 'ok', 'query': query, 'examples': [item for item, _ in rows[:limit]], 'source': dict(source), 'total_matches': len(rows)}

    def _any_order(self, query, result, limit):
        words = sorted(re.findall(r'\w+', query.casefold()))
        if not words:
            return
        rows = self._matching([_whole(word) for word in set(words)], records('lod', [_needle(max(words, key=len))], self.folder))
        close = []
        for item, _ in rows:
            text = re.findall(r'\w+', item['text'].casefold())
            windows = (text[start:start + len(words) + 2] for start in range(len(text)))
            if any(all(window.count(word) >= words.count(word) for word in words) for window in windows):
                close.append(item)
        if close:
            result.update(examples=close[:limit], not_as_typed=f'Not found as typed; {len(close)} in which these words stand near each other.')

    def _other_forms(self, results, limit):
        """Complete short results with sentences that have another form of the word, as LOD spells it."""
        found = self._search(results, 'lb') if results else {}
        chosen = {}
        for word, matches in found.items():
            best = [m[3] for m in matches if m[0][0] <= 1] or [m[3] for m in matches if m[0][0] == 2]
            if best:
                chosen[word] = best
        tables = self._tables(entry['id'] for entries in chosen.values() for entry in entries)
        wanted = {}
        for word, entries in chosen.items():
            forms = {entry['id']: {entry['lemma'], *_own_forms(entry)}.union(*(_table_forms(t) for t in tables.get(entry['id'], [])))
                     for entry in entries}
            # «Gréiss» is the plural of «Grouss» and, in small letters, a form of «gréissen»: the spelling as typed decides.
            typed = [own for own in forms.values() if word in own] or list(forms.values())
            others = {form for own in typed for form in own if form.casefold() != word.casefold() and ' ' not in form}
            if others:
                wanted[word] = (others, {entry['lemma'] for entry in entries})
        entries = list(records('lod', list({_needle(form) for forms, _ in wanted.values() for form in forms}), self.folder)) if wanted else []
        for word, (forms, lemmas) in wanted.items():
            result = results[word]
            seen = {row['text'] for row in result['examples']}
            pattern = re.compile(r'(?<!\w)(?:' + '|'.join(map(re.escape, sorted(forms, key=len, reverse=True))) + r')(?!\w)')
            rows = [(item, form) for item, form in self._matching([pattern], entries, fold=str) if item['text'] not in seen]
            rows.sort(key=lambda row: row[0]['entry'] not in lemmas)        # the word's own entry first
            more = [{'form': form, **item} for item, form in rows[:limit - len(result['examples'])]]
            if more:
                result['examples'] += more
                result['other_forms'] = 'Sentences with `form` have another form of the word; that spelling can also belong to a different word.'

    def _attach_forms(self, result, tables):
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

    def forms(self, word_or_id):
        """Return LOD's own tables and noun plurals; no forms are generated.

        An uppercase LOD ID ending in a number selects that entry directly.
        A word prefers exact lemmas, keeping every homograph, then entries
        of which it is an inflected form. Persons p1..p6 follow LOD.
        """
        return self.forms_many([word_or_id])[0]

    def forms_many(self, queries):
        """`forms` for several words or entry IDs, reading the bundled files once."""
        queries = list(queries)
        if not all(isinstance(query, str) and query.strip() for query in queries):
            raise ValueError('Enter a word or LOD entry ID')
        queries = [_clean(query) for query in queries]
        try:
            source = self._source()
            by_id = self._by_id(query for query in queries if re.fullmatch(r'[A-Z][A-Z0-9_\-]*[0-9]', query))
            # What is not an entry ID is searched as a word: «COVID-19» looks like an ID but is a word.
            found = self._search([query for query in queries if query not in by_id], 'lb')
            results = [{'status': 'ok', 'query': query, 'entries': [_present(by_id[query], 'entry id')], 'source': dict(source)}
                       if query in by_id else self._result(query, found[query], source, 5, 'lb', forms_only=True)
                       for query in queries]
            tables = self._tables(entry['id'] for result in results for entry in result['entries'])
        except DataError as error:
            results = [{'status': 'unavailable', 'query': query, 'entries': [], 'error': str(error)} for query in queries]
            tables = {}
        return [self._attach_forms(result, tables) for result in results]
