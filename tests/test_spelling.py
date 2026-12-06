"""The editor's spelling and n-rule mechanics on a small invented word list; no network, no real data."""
import json

import pytest

from conftest import write_bundle
from letztools import spelling
from letztools.data import DataError
from letztools.spelling import Spellchecker, WordList, assemble, number_requests_drop, requests_drop_by_rule, tokenize

WORDS = """\
Ball
Buch
Dag
Job
Wann
Yves
an
ass
de
mir
x
den\ta1
dann\ta2
da\tr2
en\ta1
e\tr1
kommen\ta1
komme\tr1
froen\ta1
froe\tr1
Orangen\ta=Orangë
Orangë\tr=Orangen
hunn\ta2
hu\tr2
wann\ta2
wa\tr2
Wäin\ta1
Wäi\tr1
si\tp
hien\ta1\tc
hie\tr1\tc
se\tCr1
"""
SUGGEST = json.dumps({'replacements': [['hc', 'ch']], 'similar': [['e', 'ë']], 'try': 'enrtsialohcu'})


def word_folder(folder, words=WORDS):
    forms = len([line for line in words.split('\n') if line])
    return write_bundle(folder, {'spellchecker': {'words-1.txt': words, 'suggest.json': SUGGEST}}, spellchecker={'forms': forms})


@pytest.fixture
def words(tmp_path):
    return WordList(word_folder(tmp_path))


def findings(words, text):
    return [(f['text'], f['type'], f['suggestions']) for f in Spellchecker(words).check(text)['findings']]


def test_n_is_dropped_or_restored_by_the_following_word(words):
    assert findings(words, 'den Ball') == [('den', 'n_rule', ['de'])]
    assert findings(words, 'e Dag') == [('e', 'n_rule', ['en'])]
    assert findings(words, 'e Ball an en Dag') == []
    assert findings(words, 'dann kommen mir') == [('dann', 'n_rule', ['da']), ('kommen', 'n_rule', ['komme'])]
    assert findings(words, 'de Dag') == []                         # «de» has no n-rule data in the service


def test_only_spaces_on_one_line_connect_two_words(words):
    assert findings(words, 'mir kommen, mir kommen.') == [] and findings(words, 'mir froe, mir komme.') == []
    assert findings(words, 'mir kommen  mir') == [('kommen', 'n_rule', ['komme'])]
    assert findings(words, 'mir kommen mir') == [('kommen', 'n_rule', ['komme'])]      # any Unicode space
    for broken in ['mir kommen\nmir', 'mir kommen \n mir', 'mir kommen\r\nmir', 'mir kommen\rmir', 'mir kommen\n \nmir']:
        assert findings(words, broken) == [], broken           # a new line starts a new context
    assert findings(words, 'den "Ball"') == [] and findings(words, 'den-Ball') == []   # not across quotes or hyphens


def test_the_check_reports_what_the_service_reports_and_leaves_the_judging_to_the_reader(words):
    # The guide allows «hunn si» (6.2.1), «de Wäin gëtt» (6.1.2.2) and asks for «en Job» (6.1.1).
    # The service decides word by word; its findings are reported as they are.
    assert findings(words, 'mir hunn si') == [] and findings(words, 'mir hu si') == [('hu', 'n_rule', ['hunn'])]
    assert findings(words, 'Wäin mir') == [('Wäin', 'n_rule', ['Wäi'])]
    assert findings(words, 'en Job') == [('en', 'n_rule', ['e'])]
    assert [f[0] for f in findings(words, 'mir www.example.lu')] == ['www', 'example', 'lu']
    assert set(Spellchecker(words).check('den Ball')['findings'][0]) == {'start', 'end', 'text', 'type', 'suggestions', 'following_word', 'context'}
    assert 'following_word' not in Spellchecker(words).check('Buhc')['findings'][0]


def test_capitalised_words_follow_the_service(words):
    assert findings(words, 'Dann mir') == [('Dann', 'n_rule', ['Da'])]      # as the lower-case word
    assert findings(words, 'Den Ball') == [('Den', 'n_rule', ['De'])]
    assert findings(words, 'Hien mir') == [] and findings(words, 'Hie ass') == []       # 'c': no n-rule data when capitalised
    assert findings(words, 'hien mir') == [('hien', 'n_rule', ['hie'])]
    assert findings(words, 'Se ass') == [('Se', 'n_rule', ['Sen'])] and findings(words, 'se ass') == []   # 'C': its own answer
    assert findings(words, 'Wann mir') == []                      # «Wann» is a list form of its own
    assert words.accepts('BALL') and words.accepts('ASS') and words.accepts('7') and words.accepts('x')
    assert not words.accepts('bALL') and not words.accepts('ball')
    assert spelling.capital_flags((True, True, False, False, 'hie'), 'Hien', (True, False, False, False, '')) == ['c']
    assert spelling.capital_flags((True, True, False, False, 'hie'), 'Hien', (True, True, False, False, 'Hie')) == []
    assert spelling.capital_flags((True, False, False, False, ''), 'Se', (True, False, True, True, 'Sen')) == ['Cr1']
    assert spelling.capital_flags((True, False, False, False, ''), 'Se', (False, False, False, False, '')) == ['Cx']


def test_single_characters_and_symbols(words):
    assert words.accepts('😀') and words.accepts('q') and not words.accepts('~~') and not words.accepts('世界')
    assert findings(words, 'hunn 😀') == [('hunn', 'n_rule', ['hu'])]       # the n is dropped before any single character …
    assert findings(words, 'hu i') == [('hu', 'n_rule', ['hunn'])]          # … except a, e, i, o, u, d, h, n, t, z
    for token, drops in {'b': True, 'i': False, 'é': True, 'Ä': True, 'z': False, '_': True}.items():
        assert requests_drop_by_rule(token) is drops, token


def test_numbers_follow_their_spoken_form():
    drops = {'4', '5', '6', '7', '14', '15', '16', '17', '24', '27', '40', '44', '50', '60', '70', '400', '4000000', '04'}
    keeps = {'0', '1', '2', '3', '8', '9', '10', '11', '12', '13', '18', '19', '20', '21', '30', '100', '1400', '2024'}
    assert {n for n in drops | keeps if number_requests_drop(n)} == drops
    assert requests_drop_by_rule('5G') and requests_drop_by_rule('4x') and not requests_drop_by_rule('3G')


def test_general_rule_for_tokens_outside_the_list():
    for token in ['Auto', 'en', 'Iddi', 'Ouer', 'un', 'Äppel', 'ëm', 'Éier', 'Dag', 'Haus', 'net', 'Tata', 'zou', 'ysop', 'CD', 'BH', 'SNJ', 'X1']:
        assert not requests_drop_by_rule(token), token
    for token in ['Ball', 'gutt', 'Mann', 'schéin', 'vill', 'Wee', 'çx', 'yoga', 'Yves', 'PCR', 'GPS', 'G5']:
        assert requests_drop_by_rule(token), token


def test_unknown_words_are_spelling_findings_with_ranked_suggestions(words):
    assert findings(words, 'Buhc') == [('Buhc', 'spelling', ['Buch'])]
    assert findings(words, 'Bal') == [('Bal', 'spelling', ['Ball'])]
    assert findings(words, 'Orangen mir') == [('Orangen', 'n_rule', ['Orangë'])]
    assert findings(words, 'Orange') == [('Orange', 'spelling', ['Orangë', 'Orangen'])]
    assert findings(words, 'denBall') == [('denBall', 'spelling', ['den Ball'])]
    assert findings(words, 'xyzzyq') == [('xyzzyq', 'spelling', [])]
    assert findings(words, 'froon') == [('froon', 'spelling', ['froen', 'Froen'])]
    assert findings(words, 'q' * 24) == [('q' * 24, 'spelling', [])] and findings(words, 'x' * 50000)[0][2] == []
    # An unknown following word still decides by its first letter, as in the editor.
    assert findings(words, 'den Bxll') == [('den', 'n_rule', ['de']), ('Bxll', 'spelling', ['Ball'])]


def test_decomposed_accents_and_huge_numbers_are_handled(words):
    assert findings(words, 'Wäi mir') == [] and findings(words, 'Orangë Ball') == []
    assert findings(words, 'den ' + '5' * 5000) == [('den', 'n_rule', ['de'])]
    assert findings(words, 'den １') == [] and findings(words, 'den ４') == [('den', 'n_rule', ['de'])]


def test_offsets_are_code_points_of_the_original_text(words):
    text = 'mir 😀\r\nden Ball'
    result = Spellchecker(words).check(text)
    finding, = result['findings']
    assert text[finding['start']:finding['end']] == 'den' and finding['following_word'] == 'Ball'
    assert (finding['start'], finding['end']) == (7, 10)
    assert result['status'] == 'ok' and result['word_occurrences'] == 4
    assert [t['text'] for t in tokenize('a b\n\nc') if not t['separator']] == ['a', 'b', 'c']
    assert ''.join(t['text'] for t in tokenize(text)) == text


def test_missing_data_is_an_error_not_a_clean_text(tmp_path):
    with pytest.raises(DataError):
        WordList(tmp_path)                                         # nothing installed
    word_folder(tmp_path)
    assert Spellchecker(WordList(tmp_path)).check('den Ball')['status'] == 'ok'
    (tmp_path / 'words-1.txt').write_text('den\n', encoding='utf-8')    # fewer forms than the summary promises
    with pytest.raises(DataError):
        WordList(tmp_path)
    (tmp_path / 'words-1.txt').unlink()
    with pytest.raises(DataError):
        WordList(tmp_path)
    word_folder(tmp_path, 'den\t?\n')                              # a form the build had no answer for
    with pytest.raises(DataError):
        Spellchecker(WordList(tmp_path)).check('den')
    rows, found = assemble('den Ball', {'den': {'correct': True}}, {})   # an incomplete live answer (tools/compare_live.py)
    assert rows[0]['status'] == 'unavailable' and found == []


def test_flags_round_trip_the_service_answer():
    rows = {'den': (True, True, False, False, 'de'), 'dann': (True, True, False, False, 'da'),
            'Orangen': (True, True, False, True, 'Orangë'), 'Orangë': (True, False, True, False, 'Orangen'),
            'hu': (True, False, True, False, 'hunn'), 'Ball': (True, False, False, True, ''),
            'si': (True, False, False, False, ''), 'GPS': (True, False, False, True, ''), 'xx': (False, False, False, True, '')}
    for word, row in rows.items():
        flags = spelling.encode_flags(word, row)
        data = spelling.decode_flags(word, flags.split('\t') if flags else [])
        assert (data['correct'], data['n_rule_applicable'], data['n_rule_reversible'],
                data['n_rule_applicable_for_previous_word'], data.get('n_rule_variant', '')) == row, word
    assert spelling.encode_flags('Ball', rows['Ball']) == '' and spelling.encode_flags('si', rows['si']) == 'p'


def test_rejects_wrong_argument_types(words):
    with pytest.raises(ValueError):
        Spellchecker(words).check(None)
    with pytest.raises(ValueError):
        Spellchecker(words).check('den', max_suggestions=0)
