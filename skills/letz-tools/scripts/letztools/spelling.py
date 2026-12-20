"""Offline spelling and n-rule check: what spellchecker.lu would mark.

Nothing here opens a network connection. The bundled data holds every form of
the word list behind spellchecker.lu together with the n-rule metadata that the
official service returns for it. The logic below is the published editor's:
a word's own metadata is combined with the word that follows it. Nothing is
added to that and nothing is left out; judging a finding is the reader's part.
"""
from __future__ import annotations

import json
import time
import unicodedata

from .data import DATA, DataError, bundled_files, read, sources

SEPARATORS = frozenset(" \n\r\t ​.,;:!?’/'\"@<>{}[]=*&$€#+-„“”«»()%§°²³£µ×÷…–—‘‚‹›•©®™№¶‰‱´″‴‵‶‷")
JS_WHITESPACE = '\t\n\v\f\r                  　﻿'
LINE_BREAKS = frozenset('\n\r\v\f\x1c\x1d\x1e\x85  ')
# The service's general rule for tokens outside its list: the n is kept before these.
VOWELS = frozenset('aeiouäöüéë')
KEEPS_N = VOWELS | frozenset('dhntz')
DROPPING_DIGITS = frozenset({4, 5, 6, 7})      # véier, fënnef, sechs, siwen
LETTER_NAMES_DROPPING_N = frozenset('GKPQVW')  # all-capitals abbreviations, as the service decides them
DEEP_SEARCH_SECONDS = 3.0      # the two-slip search stops after this much time per text
DEEP_SEARCH_MAX_LENGTH = 20    # longer unknown tokens are rarely two slips from a word
DEEP_SEARCH_LETTERS = 24       # the commonest letters are enough for a second slip
DEEP_SEARCH_WORDS = 40         # per text; further unknown words get one-slip suggestions
SUGGEST_MAX_LENGTH = 40        # a longer unknown token is not a typo of a word


def _is_separator(char: str) -> bool:
    return char in SEPARATORS or char.isspace() or char in JS_WHITESPACE


def tokenize(text: str) -> list[dict]:
    """Split into words and separators; offsets are code points of `text` itself."""
    spans = []
    index, length = 0, len(text)
    while index < length:
        start, separator = index, _is_separator(text[index])
        index += 1
        while index < length and _is_separator(text[index]) == separator:
            index += 1
        spans.append({'text': text[start:index], 'start': start, 'end': index, 'separator': separator})
    return spans


def _only_spaces(separator: str) -> bool:
    """Two words are compared only across spaces on one line."""
    return all((char.isspace() or char in JS_WHITESPACE) and char not in LINE_BREAKS for char in separator)


def assemble(text: str, metadata: dict, suggestions: dict, spans=None) -> tuple[list, list]:
    """Combine per-word metadata with the following word, as the editor does.

    A form the service calls incorrect is a spelling finding. Otherwise it is
    an n-rule finding when it can lose its n and the next word asks for that,
    or when it can take an n and the next word does not ask to drop it.
    """
    spans = tokenize(text) if spans is None else spans
    words, findings = [], []
    for index, span in enumerate(spans):
        if span['separator']:
            continue
        following = ''
        if index + 2 < len(spans) and _only_spaces(spans[index + 1]['text']):
            following = spans[index + 2]['text']
        data = metadata.get(span['text'])
        valid = (isinstance(data, dict) and type(data.get('correct')) is bool
                 and (not data['correct'] or all(type(data.get(key)) is bool for key in
                      ('n_rule_applicable', 'n_rule_reversible', 'n_rule_applicable_for_previous_word'))))
        status = 'correct' if valid else 'unavailable'
        if valid and not data['correct']:
            status = 'spelling'
        elif valid and following and (data['n_rule_applicable'] or data['n_rule_reversible']):
            next_data = metadata.get(following)
            next_flag = next_data.get('n_rule_applicable_for_previous_word') if isinstance(next_data, dict) else None
            if type(next_flag) is not bool:
                status = 'unavailable'
            elif data['n_rule_applicable'] and next_flag or data['n_rule_reversible'] and not next_flag:
                status = 'n_rule'
        words.append({**span, 'following_word': following, 'status': status})
        if status in ('spelling', 'n_rule'):
            proposed = suggestions.get(span['text'], []) if status == 'spelling' else [data.get('n_rule_variant')]
            finding = {'start': span['start'], 'end': span['end'], 'text': span['text'], 'type': status,
                       'suggestions': [x for x in proposed if isinstance(x, str) and x]}
            if status == 'n_rule':
                finding['following_word'] = following
            finding['context'] = text[max(0, span['start']-40):min(len(text), span['end']+40)]
            findings.append(finding)
    return words, findings


# ---------------------------------------------------------------- per-word rules

def number_requests_drop(digits: str) -> bool:
    """Numbers follow their spoken form: «de 5. Abrëll», «den 20. Abrëll»."""
    if not digits.isascii():                        # full-width and other decimal digits
        digits = ''.join(str(unicodedata.decimal(char)) for char in digits)
    text = digits.lstrip('0')
    if not text:
        return False                                # null
    group = int(text[:len(text) % 3 or 3])          # the part spoken first
    if group >= 100:
        lead = group // 100                         # 1 is «honnert»
    elif group >= 20:
        lead = group % 10 or group // 10            # units are spoken before tens
    elif group >= 10:
        lead = group - 10 if group in (14, 15, 16, 17) else 0
    else:
        lead = group
    return lead in DROPPING_DIGITS


def requests_drop_by_rule(token: str) -> bool:
    """Does a preceding word lose its n before this token?

    The official service's general rule, measured on tokens outside its list.
    Words in the list carry the service's own answer wherever it differs.
    """
    if not token:
        return False
    digits = 0
    while digits < len(token) and token[digits].isdecimal():
        digits += 1
    if digits:
        return number_requests_drop(token[:digits])  # «4G», «5x»: the number is spoken first
    if len(token) == 1:
        return token not in 'aeioudhntz'             # a single character: only these keep the n
    if len(token) > 1 and token.isupper():
        return token[0] in LETTER_NAMES_DROPPING_N   # abbreviations are spelled out
    first = token[0].lower()
    if not first.isalpha():
        return any(char.isalnum() for char in token)
    if token[0] == 'y':                              # [j] before a vowel, [i] before a consonant
        return not (token[1:2].isalpha() and token[1] not in VOWELS)
    return first not in KEEPS_N


def encode_flags(word: str, row) -> str:
    """Pack the service's answer for one word (used by tools/build_data.py)."""
    correct, applicable, reversible, previous, variant = row
    flags = []
    if not correct:
        flags.append('x')
    if applicable:
        if variant == word[:-1]: flags.append('a1')
        elif variant == word[:-2]: flags.append('a2')
        elif word.endswith('en') and variant == word[:-2] + 'ë': flags.append('ae')
        else: flags.append('a=' + variant)
    if reversible:
        if variant == word + 'n': flags.append('r1')
        elif variant == word + 'nn': flags.append('r2')
        elif word.endswith('ë') and variant == word[:-1] + 'en': flags.append('re')
        else: flags.append('r=' + variant)
    if previous != requests_drop_by_rule(word):
        flags.append('p')
    return '\t'.join(flags)


def decode_flags(word: str, flags) -> dict:
    data = {'correct': True, 'n_rule_applicable': False, 'n_rule_reversible': False,
            'n_rule_applicable_for_previous_word': requests_drop_by_rule(word)}
    for flag in flags:
        kind, code = flag[:1], flag[1:]
        if kind == 'x':
            data['correct'] = False
        elif kind == 'p':
            data['n_rule_applicable_for_previous_word'] = not data['n_rule_applicable_for_previous_word']
        elif kind == 'a':
            data['n_rule_applicable'] = True
            data['n_rule_variant'] = (word[:-1] if code == '1' else word[:-2] if code == '2'
                                      else word[:-2] + 'ë' if code == 'e' else code[1:])
        elif kind == 'r':
            data['n_rule_reversible'] = True
            data['n_rule_variant'] = (word + 'n' if code == '1' else word + 'nn' if code == '2'
                                      else word[:-1] + 'en' if code == 'e' else code[1:])
        elif kind == '?':
            raise DataError('The word list data is incomplete. Reinstall LëtzTools.')
    return data                                     # 'c' and 'C…' describe the capitalised form, see WordList


def capital_flags(lower_row, capital: str, capital_row) -> list:
    """How the service treats «Hien» where only «hien» is a list form (used by tools/build_data.py).

    Usually the capitalised form has the n-rule data of the lower-case one and
    nothing is stored. 'c': it has none. 'C' + flag: it has data of its own.
    """
    correct, applicable, reversible, previous, variant = capital_row
    if not correct:
        return ['Cx']
    inherited = lower_row[4][:1].upper() + lower_row[4][1:] if lower_row[1] or lower_row[2] else ''
    extra = ['Cp'] if previous != requests_drop_by_rule(capital) else []
    if (applicable, reversible, variant if applicable or reversible else '') == (lower_row[1], lower_row[2], inherited):
        return extra
    if not applicable and not reversible:
        return ['c'] + extra
    return ['C' + flag for flag in encode_flags(capital, capital_row).split('\t')]


# ---------------------------------------------------------------- word list

class WordList:
    """Every official form, with the service's n-rule metadata for the flagged ones."""

    def __init__(self, folder=None):
        folder = folder or DATA
        self.flags = {}
        self.plain = set()
        files = [path for path in bundled_files('spellchecker', folder) if path.name.startswith('words-')]
        for path in files:
            for line in read(path).split('\n'):
                if not line:
                    continue
                word, tab, rest = line.partition('\t')
                if tab:
                    self.flags[word] = rest.split('\t')
                else:
                    self.plain.add(word)
        expected = sources(folder=folder).get('sources', {}).get('spellchecker', {}).get('forms')
        if not files or len(self.plain) + len(self.flags) != expected:
            raise DataError('The word list data is incomplete. Reinstall LëtzTools.')
        self._suggest = None
        self.folder = folder

    def __contains__(self, word):
        return word in self.plain or word in self.flags

    def exact(self, word):
        if word in self.plain:
            return decode_flags(word, ())
        if word in self.flags:
            return decode_flags(word, self.flags[word])
        return None

    def metadata(self, token: str) -> dict:
        """The service's answer for any token, in the list or not."""
        data = self.exact(token)
        if data is not None:
            return data
        data = {'correct': False, 'n_rule_applicable': False, 'n_rule_reversible': False,
                'n_rule_applicable_for_previous_word': requests_drop_by_rule(token)}
        if token.isdecimal() or len(token) == 1:    # numbers and any single character are accepted
            data['correct'] = True
        elif token[:1].isupper() and token[1:] == token[1:].lower():
            # A lower-case list word written with a capital, as at the start of a sentence.
            lower = token[:1].lower() + token[1:]
            entry = self.exact(lower)
            if entry is not None and entry['correct']:
                flags = self.flags.get(lower, ())
                data = decode_flags(token, [flag[1:] for flag in flags if flag[:1] == 'C'])
                if 'c' not in flags and not (data['n_rule_applicable'] or data['n_rule_reversible']) and 'n_rule_variant' in entry:
                    variant = entry['n_rule_variant']
                    data.update(n_rule_applicable=entry['n_rule_applicable'], n_rule_reversible=entry['n_rule_reversible'],
                                n_rule_variant=variant[:1].upper() + variant[1:])
        elif len(token) > 1 and token.isupper():
            if any((self.exact(form) or {}).get('correct') for form in (token.lower(), token.capitalize())):
                data['correct'] = True
        return data

    def accepts(self, token: str) -> bool:
        return self.metadata(token)['correct']

    # ------------------------------------------------------------ suggestions

    def _tables(self):
        if self._suggest is None:
            try:
                raw = json.loads(read(self.folder / 'suggest.json'))
                if not (isinstance(raw, dict) and isinstance(raw.get('replacements'), list) and isinstance(raw.get('similar'), list)):
                    raise ValueError('unexpected tables')
            except ValueError:
                raise DataError('The suggestion tables are unreadable. Reinstall LëtzTools.') from None
            letters = dict.fromkeys(raw.get('try') or 'enrtsialohcugmpdkfébzwäëv')
            letters.update(dict.fromkeys('abcdefghijklmnopqrstuvwxyzäëéèêüöôûîâàçï'))
            self._suggest = (raw.get('replacements', []), raw.get('similar', []),
                             [c for c in letters if c.isalpha() and c.islower()])
        return self._suggest

    def suggest(self, word: str, limit: int = 8, deep: bool = True) -> list[str]:
        """Close official forms, most plausible first. Candidates, not verdicts.

        One slip away first (the list's own replacement table, similar letters,
        a dropped, doubled, swapped, missing or wrong letter, a missing space).
        Only if that finds nothing, and `deep` is set, two slips away.
        """
        if len(word) > SUGGEST_MAX_LENGTH or not any(char.isalpha() for char in word):
            return []
        replacements, similar, letters = self._tables()
        plain, flags = self.plain, self.flags
        scores = {}

        def known(piece):
            # A list form, or a lower-case list form written with a capital.
            if piece in plain or piece in flags:
                return True
            lowered = piece[:1].lower() + piece[1:]
            return lowered != piece and (lowered in plain or lowered in flags)

        def offer(candidate, cost):
            if candidate == word or len(candidate) < 2 and len(word) > 1:
                return                              # a lone letter is never a useful correction
            if all(map(known, candidate.split(' '))) and cost < scores.get(candidate, 99):
                scores[candidate] = cost

        def variants(base, weight, alphabet, begin=0, split=True):
            """Yield (candidate, cost, position) for every single slip at or after `begin`."""
            lower = base.lower()
            for wrong, right in replacements:               # the list's own common confusions
                start = lower.find(wrong, begin)
                while start >= 0:
                    yield base[:start] + right + base[start + len(wrong):], weight, start
                    start = lower.find(wrong, start + 1)
            for group in similar:                           # look-alike and sound-alike letters
                for source in group:
                    start = base.find(source, begin)
                    while start >= 0:
                        for target in group:
                            if target != source:
                                yield base[:start] + target + base[start + len(source):], weight + 0.5, start
                        start = base.find(source, start + 1)
            for index in range(begin, len(base) + 1):
                head, tail = base[:index], base[index:]
                if tail:
                    doubled = index > 0 and base[index - 1] == tail[0]
                    yield head + tail[1:], weight + (1 if doubled else 2), index          # one letter too many
                    yield head + tail[0] + tail, weight + 1, index                         # a missing double letter
                if len(tail) > 1 and tail[0] != tail[1]:
                    yield head + tail[1] + tail[0] + tail[2:], weight + 1.5, index       # swapped letters
                for letter in alphabet:
                    yield head + letter + tail, weight + 2, index                         # a missing letter
                    if tail and letter != tail[0]:
                        yield head + letter + tail[1:], weight + 2, index                 # a wrong letter
                if split and 1 < index < len(base) - 1:
                    yield head + ' ' + tail, weight + 3, index                            # two words run together

        def case_forms(candidate):
            yield candidate
            if ' ' in candidate:
                return
            if candidate[:1].islower():
                yield candidate[:1].upper() + candidate[1:]                               # nouns take a capital
            elif candidate[1:] == candidate[1:].lower():
                yield candidate[:1].lower() + candidate[1:]

        for form in case_forms(word):
            offer(form, 0.5)
        first = list(variants(word, 0, letters))
        for candidate, cost, _ in first:
            for form in case_forms(candidate):
                offer(form, cost + (0 if form == candidate else 0.5))
        if not scores and deep and 4 <= len(word) <= DEEP_SEARCH_MAX_LENGTH:
            # Two slips, each pair tried once: the second at or after the first.
            common = letters[:DEEP_SEARCH_LETTERS]
            lower_case = word[:1].islower()
            seen = set()
            for candidate, cost, position in first:
                if ' ' in candidate or candidate in seen:
                    continue
                seen.add(candidate)
                for second, total, _ in variants(candidate, cost + 1, common, max(0, position - 1), split=False):
                    if second in plain or second in flags:
                        offer(second, total)
                    elif lower_case:                # a noun typed without its capital
                        capital = second[:1].upper() + second[1:]
                        if capital in plain or capital in flags:
                            offer(capital, total + 0.5)

        def order(item):
            candidate, cost = item
            prefix = 0
            for a, b in zip(candidate.casefold(), word.casefold()):
                if a != b:
                    break
                prefix += 1
            return (cost, candidate[:1].isupper() != word[:1].isupper(), -prefix, abs(len(candidate) - len(word)), candidate)
        return [candidate for candidate, _ in sorted(scores.items(), key=order)[:limit]]


_SHARED = None


def word_list() -> WordList:
    global _SHARED
    if _SHARED is None:
        _SHARED = WordList()
    return _SHARED


class Spellchecker:
    def __init__(self, words=None):
        self._words = words

    @property
    def words(self):
        if self._words is None:
            self._words = word_list()
        return self._words

    def check(self, text: str, *, max_suggestions: int = 8, include_tokens: bool = False, review: bool = False) -> dict:
        """Findings for a whole text. Offsets are code points; `end` is exclusive."""
        if not isinstance(text, str):
            raise ValueError('The text must be a string.')
        if type(max_suggestions) is not int or max_suggestions < 1:
            raise ValueError('max_suggestions must be a positive integer.')
        words = self.words
        spans = tokenize(text)
        distinct = list(dict.fromkeys(span['text'] for span in spans if not span['separator']))
        # Decomposed accents (ë typed as e + ¨) are looked up in their composed form.
        composed = {token: unicodedata.normalize('NFC', token) for token in distinct}
        metadata = {token: words.metadata(composed[token]) for token in distinct}
        candidates = distinct
        if review:
            from .review import annotate, join_compounds, outside, protected_spans
            protected = protected_spans(text)
            editorial = list(join_compounds(text, spans, words)) if '-' in text else spans
            candidates = dict.fromkeys(s['text'] for s in outside(editorial, protected) if not s['separator'])
        deadline = time.monotonic() + DEEP_SEARCH_SECONDS
        suggestions = {}
        for position, token in enumerate(token for token in candidates if token in metadata and not metadata[token]['correct']):
            deep = position < DEEP_SEARCH_WORDS and time.monotonic() < deadline
            suggestions[token] = words.suggest(composed[token], max_suggestions, deep=deep)
        rows, findings = assemble(text, metadata, suggestions, spans)
        result = {'status': 'ok', 'word_occurrences': len(rows), 'findings': findings, 'source': sources('spellchecker')}
        if review:
            result['raw_findings_total'] = len(findings)
            result['protected_count'] = len(protected)
            if len(editorial) != len(spans):
                expanded = dict(metadata)
                for span in editorial:
                    term = span['text']
                    if not span['separator'] and term not in expanded:
                        expanded[term] = words.metadata(unicodedata.normalize('NFC', term))
                _, findings = assemble(text, expanded, suggestions, editorial)
            result['findings'] = annotate(text, findings, protected)
        if include_tokens:
            result['tokens'] = rows
            result['metadata'] = metadata
        return result
