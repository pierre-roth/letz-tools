"""Editorial guidance beside the raw spelling check. Never rewrite the draft."""
from __future__ import annotations

from functools import lru_cache
import re
import unicodedata

from .data import records
from .spelling import number_requests_drop

# Preserve offsets in the original draft. Protect explicit addresses,
# inline code and reference numbers. Names, towns and loanwords need a reader's judgment.
PROTECTED = re.compile(
    r'(?P<url>\b(?:https?://|www\.)[^\s<>"«»]+)'
    r'|(?P<email>(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+)'
    r'|(?P<reference>\b(?-i:[A-Z]{2,8})-[0-9]{2,}(?:-[0-9]+)*\b)'
    r'|(?P<code>\x60[^\x60\r\n]+\x60)', re.IGNORECASE)
SPACE = r'[ \t\u00a0\u202f]+'
ARTICLE = re.compile(r'(?<![\w-])([Dd]en?|[Ee]n?)' + SPACE + r'([CcGgJjOoUuYy]\w+)(?![\w-])')
DATE = re.compile(
    r'(?<![\w-])(?P<article>[Dd]en?)' + SPACE + r'(?P<day>[1-9]|[12][0-9]|3[01])\.' + SPACE +
    r'(?:Januar|Februar|Mäerz|Abrëll|Mee|Juni|Juli|August|September|Oktober|November|Dezember)\b')
OPTIONAL = frozenset('si se säin seng sech sou säi senger sengem senge sengen'.split())
# Only consider clear divergences between the written and spoken onset.
# Exact lemmas only. Homographs lacking a reading or with conflicting
# readings must never become a confident recommendation.
INITIALS = 'cgjouy'


def _onset(lemma, ipa):
    sound = ipa.replace('ˈ', '').replace('ˌ', '')
    first = lemma[0].casefold()
    if first in 'cgj' and sound.startswith(('dʒ', 'tʃ', 'ts')):
        return True
    if first == 'y' and sound.startswith(('i', 'y')):
        return True
    if first in 'ou' and sound.startswith(('j', 'w')):
        return False
    return None


@lru_cache(maxsize=1)
def _pronunciations():
    """Keep only LOD evidence relevant to §6.1.1. Reuse it across drafts."""
    evidence = {}
    for entry in records('lod', [f'"lemma":"{letter}' for letter in INITIALS]):
        word = entry['lemma']
        if not word.isalpha() or word[0].casefold() not in INITIALS:
            continue
        evidence.setdefault(word, []).append((entry.get('ipa') or '', entry['id']))
    return {word: readings for word, readings in evidence.items()
            if any(_onset(word, ipa) is not None for ipa, _ in readings)}


def _sound_advice(token, following):
    word = unicodedata.normalize('NFC', following)
    if not word.isalpha() or word[0].casefold() not in INITIALS:
        return None
    readings = _pronunciations().get(word)
    if not readings:
        return None
    verdicts = {_onset(word, ipa) for ipa, _ in readings}
    evidence = [{'id': entry, 'ipa': ipa or None} for ipa, entry in readings]
    if len(verdicts) != 1 or None in verdicts:
        return {'action': 'check_context', 'section': '6.1.1', 'lod': evidence,
                'reason': 'Check the intended sense. LOD readings differ or are incomplete.'}
    keep = verdicts.pop()
    fits = token.casefold().endswith('n') == keep
    prefix = 'For an article with this pronunciation, ' if token.casefold() in {'e', 'en', 'de', 'den'} else 'For this pronunciation, '
    return {'action': 'keep' if fits else 'check_context', 'section': '6.1.1', 'lod': evidence,
            'reason': prefix + ('keep the final n.' if keep else 'drop the final n.')}


def join_compounds(text, spans, words):
    """Read an entire hyphen chain as one word only if the list knows it.

    The joined form supplies its own final-n metadata. Keep the original
    positions and never accept isolated fragments of an unknown chain.
    """
    index = 0
    while index < len(spans):
        start = index
        if not spans[start]['separator']:
            while index + 2 < len(spans) and spans[index + 1]['text'] == '-':
                index += 2
            if index > start:
                left, right = spans[start]['start'], spans[index]['end']
                term = text[left:right]
                if words.accepts(unicodedata.normalize('NFC', term)):
                    yield {'start': left, 'end': right, 'text': term, 'separator': False}
                    index += 1
                    continue
        yield from spans[start:index+1]
        index += 1


def protected_spans(text):
    """Half-open spans of literals. Do not spend the typo-search budget on their pieces."""
    return [(m.start(), m.end(), m.lastgroup) for m in PROTECTED.finditer(text)]


def outside(spans, protected):
    """Walk ordered, disjoint intervals in linear time."""
    intervals = iter(protected)
    boundary = next(intervals, None)
    for span in spans:
        while boundary and boundary[1] <= span['start']:
            boundary = next(intervals, None)
        if not boundary or boundary[0] >= span['end']:
            yield span


def _matches(pattern, text, protected):
    candidates = ({'start': m.start(), 'end': m.end(), 'match': m} for m in pattern.finditer(text))
    for span in outside(candidates, protected):
        yield span['match']


def guidance(finding, prefix):
    if finding['text'][:1].isupper():
        if re.search(r'\b(?:Madamm|Här|Monsieur|Madame|Dr\.)[ \t]+$', prefix):
            return {'action': 'check_context', 'section': '6.3',
                    'reason': 'Possible surname after a title. Preserve the supplied spelling.'}
        if re.search(r'\b[Zz]u[ \t]+$', prefix) and finding['type'] == 'n_rule':
            return {'action': 'check_context', 'section': '6.4',
                    'reason': 'For a town or city name ending in -en, the n may stay.'}
    if finding['type'] == 'spelling':
        note = 'Check for a name or acronym before editing.' if finding['text'][:1].isupper() else 'Unlisted form.'
        return {'action': 'verify', 'reason': note}
    word = unicodedata.normalize('NFC', finding['following_word'])
    if word.casefold() in OPTIONAL:
        return {'action': 'check_context', 'section': '6.2.1',
                'reason': 'Optional before sou or the listed pronouns and their forms. Keep either valid spelling.'}
    sound = _sound_advice(finding['text'], word)
    if sound:
        return sound
    if finding['text'].endswith('äin') and finding['text'][0].isupper():
        return {'action': 'check_context', 'section': '6.1.2.2',
                'reason': 'For a noun in -äin the n may stay. Check for a compound.'}
    return {'action': 'verify', 'section': '6.1.1', 'reason': 'Check pronunciation and exceptions.'}


def annotate(text, findings, protected):
    """One item per location. A date can be absent from the word-list findings."""
    reviewed = {}
    starts = {start for start, _, _ in protected}
    for finding in outside(findings, protected):
        start = finding['start']
        advice = guidance(finding, text[max(0, start-32):start])
        if finding['type'] == 'n_rule':
            end = finding['end']
            while end < len(text) and text[end].isspace():
                end += 1
            if end in starts:
                advice = {'action': 'check_context', 'reason': 'The next token starts a protected span.'}
        item = {**finding, **advice}
        if advice['action'] in ('keep', 'check_context'):
            item['suggestions'] = []
        reviewed[item['start']] = item

    # The raw checker can miss an article. Its grammatical role must
    # still be established in context (de and e can also be pronouns).
    for match in _matches(ARTICLE, text, protected):
        start, end = match.span(1)
        if start in reviewed:
            continue
        advice = _sound_advice(match[1], match[2])
        if not advice or advice['action'] == 'keep':
            continue
        reviewed[start] = {'start': start, 'end': end, 'text': match[1], 'type': 'n_rule',
                           **advice, 'following_word': match[2], 'suggestions': [],
                           'context': text[max(0, start-40):min(len(text), end+40)]}

    for match in _matches(DATE, text, protected):
        article = match['article']
        expected = article[:2] + ('' if number_requests_drop(match['day']) else 'n')
        start, end = match.span('article')
        if article == expected:
            reviewed.pop(start, None)
            continue
        reviewed[start] = {'start': start, 'end': end, 'text': article, 'type': 'date_article',
                           'action': 'correct', 'section': '6.1.1', 'suggestions': [expected],
                           'reason': 'The spoken ordinal determines the final n.',
                           'context': text[max(0, start-40):min(len(text), end+40)]}
    return [reviewed[start] for start in sorted(reviewed)]
