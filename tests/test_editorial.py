"""Public behavior on the bundled edition. No live services."""
import json
from pathlib import Path
import subprocess
import sys

from letztools.cli import brief_lookup, compact_lookup
from letztools.data import bundled_files
from letztools.lod import Dictionary
from letztools.orthography import OrthographyGuide, TOPICS
from letztools.passages import COLUMNS, passages
from letztools.spelling import Spellchecker

ENTRY = Path(__file__).resolve().parents[1] / 'skills/letz-tools/scripts/letztools.py'


def test_number_variants_beat_notes_and_fragments():
    dictionary = Dictionary()
    for language, wanted in {
        'fr': {'documents': 'Dokument', 'demandes': 'Ufro', 'contrats': 'Vertrag', 'enfants': 'Kand', 'adresses': 'Adress'},
        'de': {'Kinder': 'Kand', 'Anträge': 'Ufro', 'Verträge': 'Vertrag', 'Bücher': 'Buch', 'Ämter': 'Amt'},
        'en': {'cases': 'Fall', 'children': 'Kand'},
    }.items():
        for result in dictionary.lookup_many(wanted, language=language):
            top = result['entries'][:2]
            assert wanted[result['query']] in {entry['lemma'] for entry in top}, result['query']
            assert top[0]['matched_as'].startswith('translation in another form')
            assert compact_lookup(result)['entries'][0]['meanings'][0]['matches_search']
    assert dictionary.lookup('document', language='fr')['entries'][0]['matched_as'] == 'translation'


def test_expression_visible_even_when_late_in_source():
    queries = ['an der Rei', 'Dag vun der Aarbecht', 'wann et gutt geet']
    for result in Dictionary().lookup_many(queries):
        entry = result['entries'][0]
        assert entry['matched_as'] == 'expression'
        assert not any(m.get('matches_search') for m in entry['meanings'][:6])
        first = compact_lookup(result)['entries'][0]['meanings'][0]
        assert result['query'] in first['expression'] and first['matches_search']
        assert result['query'] in brief_lookup(result)['entries'][0]['senses'][0]


def test_topic_targets_exist_and_explicit_sections_never_fall_back():
    book = OrthographyGuide()
    for keys, _, _ in TOPICS:
        for key in keys.split():
            assert book.rule(key)['status'] == 'ok'
    for term, section in [('du oder Dir', '8.7.4'), ('hyphen', '9.1.1'), ('trait d’union', '9.1.1'),
                          ('comma', '10.3.1.1'), ('Anrede', '8.7.4'), ('n-rule', '6.1.1')]:
        first = book.search(term)['hits'][0]
        assert first['section'] == section and first['source_url'] == book.rule(section)['source_url']
    for term in ['6.9.9', '§ 6.9.9', '§11', '6..1', '§bogus']:
        result = book.search(term)
        assert result['status'] in ('not_found', 'invalid_request') and result['hits'] == []


def test_review_is_opt_in_and_preserves_original_offsets():
    text = '😀 Si hu sech getraff. Hien huet en Job. Mir gesinn eis de 20. Dezember. Den 5. Abrëll.'
    checker = Spellchecker()
    raw, review = checker.check(text), checker.check(text, review=True)
    assert [f['text'] for f in raw['findings']] == ['hu', 'en', 'Den']
    assert review['raw_findings_total'] == 3
    assert [(text[f['start']:f['end']], f['action'], f['suggestions']) for f in review['findings']] == [
        ('hu', 'check_context', []), ('en', 'keep', []), ('de', 'correct', ['den']), ('Den', 'correct', ['De'])]
    assert review['findings'][0]['section'] == '6.2.1'
    assert checker.check(text) == raw


def test_review_dates_all_days_and_boundaries():
    # Days starting with véier, fënnef, sechs or siwen, including compound numbers.
    drop = {4, 5, 6, 7, 14, 15, 16, 17, 24, 25, 26, 27}
    good, bad, expected = [], [], []
    for day in range(1, 32):
        article = 'de' if day in drop else 'den'
        expected.append([article])
        good.append(f'{article} {day}. Mee')
        bad.append(f'{"den" if article == "de" else "de"} {day}.\u00a0Mee')
    checker = Spellchecker()
    assert not checker.check(', '.join(good), review=True)['findings']
    assert [f['suggestions'] for f in checker.check(', '.join(bad), review=True)['findings']] == expected
    boundary = 'de 20. Rapport. de 32. Mee. de 20.\nMee. de 20. Dezemberfest.'
    assert not any(f['type'] == 'date_article' for f in checker.check(boundary, review=True)['findings'])


def test_review_skips_literals_without_skipping_repeated_words_in_prose():
    text = 'info+test@example.org, https://example.org/path?q=Buhc www.example.org ' + chr(96) + 'de 20. Mee' + chr(96) + ' Buhc.'
    done = subprocess.run([sys.executable, '-I', '-S', str(ENTRY), 'check', '--review', '--file', '-', '--offsets'],
                          input=text, text=True, capture_output=True, check=True, encoding='utf-8')
    result = json.loads(done.stdout)
    assert result['protected_count'] == 4
    finding, = result['findings']
    assert finding['start'] == text.rindex('Buhc') and finding['suggestions'][0] == 'Buch'


def test_parallel_passages_are_verbatim_even_when_spelling_is_questionable():
    sample = passages(['front line of patient care'], 'en')[0]['examples'][0]
    row, = [dict(zip(COLUMNS, line.split('\t'))) for path in bundled_files('translations')
            for line in path.read_text(encoding='utf-8').splitlines() if 'front line of patient care' in line]
    assert sample['lb'] == row['lb'] and sample['en'] == row['en']


def test_singular_idioms_are_not_reinterpreted_as_plural_translations():
    results = Dictionary().lookup_many(['in place', 'in places'], language='en')
    assert results[0]['entries'][0]['lemma'] == 'bäihalen'
    assert not any(e['lemma'] == 'plazeweis' for e in results[0]['entries'])
    assert results[1]['entries'][0]['lemma'] == 'plazeweis'
    assert Dictionary().lookup('in place', language='en') == results[0]


def test_brief_examples_keep_the_source_and_explicit_limits():
    def examples(*args):
        out = subprocess.check_output([sys.executable, '-I', '-S', str(ENTRY), 'examples', *args])
        return json.loads(out)
    for args in [('Haus',), ('documents', '--language', 'fr')]:
        short = examples(*args, '--brief')
        assert len(short['examples']) == 3 and short['source']
        assert short == examples(*args, '--limit', '3')
        assert len(examples(*args, '--brief', '--limit', '1')['examples']) == 1


def test_review_distinguishes_context_from_required_corrections():
    text = 'Hien huet e Job. D’Madamm Rinnen kënnt méi spéit. Zu Lëntgen brennt et. LU-257.'
    review = Spellchecker().check(text, review=True)
    assert review['protected_count'] == 1
    assert [(item['text'], item['section']) for item in review['findings']] == [
        ('e', '6.1.1'), ('Rinnen', '6.3'), ('Lëntgen', '6.4')]
    assert all(item['action'] == 'check_context' and not item['suggestions'] for item in review['findings'])


def test_hyphenated_forms_are_checked_as_a_whole_only_when_listed():
    text = 'De Rendez-vous ass muer. Rendez-vousen am Mee. Rendez-vousen fir muer. Rendez-vouz.'
    checker = Spellchecker()
    raw = checker.check(text, include_tokens=True)
    result = checker.check(text, review=True, include_tokens=True)
    assert result['tokens'] == raw['tokens'] and result['metadata'] == raw['metadata']
    assert [i['text'] for i in result['findings']] == ['Rendez-vousen', 'Rendez', 'vouz']
    assert result['findings'][0]['suggestions'] == ['Rendez-vouse']
    for item in result['findings']:
        assert text[item['start']:item['end']] == item['text']


def test_pronunciation_uses_lod_beyond_book_examples_and_leaves_uncertainty_visible():
    checker = Spellchecker()
    text = 'en Checkup. e Cello. en Jeep. e Journal. en Userin. den Joker.'
    rows = checker.check(text, review=True)['findings']
    by_word = {item['following_word']: item for item in rows if item['type'] == 'n_rule'}
    assert 'Journal' not in by_word
    assert by_word['Checkup']['action'] == by_word['Joker']['action'] == 'keep'
    assert by_word['Checkup']['lod'][0]['ipa'].startswith('tʃ')
    assert by_word['Cello']['action'] == 'check_context'
    assert by_word['Userin']['action'] == 'check_context'
    assert by_word['Jeep']['action'] == 'check_context'
    assert any(reading['ipa'] is None for reading in by_word['Jeep']['lod'])
    assert all('lod' not in f for f in checker.check(text)['findings'])


def test_incomplete_or_conflicting_pronunciation_never_authorizes_an_edit(monkeypatch):
    from letztools import review
    monkeypatch.setattr(review, '_pronunciations', lambda: {
        'Jora': [('dʒora', 'SYN1'), ('ʒora', 'SYN2')],
        'Cora': [('tʃora', 'SYN3'), ('', 'SYN4')],
    })
    assert review._sound_advice('en', 'Jora')['action'] == 'check_context'
    assert review._sound_advice('e', 'Cora')['action'] == 'check_context'
    assert review._sound_advice('en', 'Unknown') is None
