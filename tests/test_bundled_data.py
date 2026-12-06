"""The references that ship with the skill: integrity, and the commands on real data."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from letztools import spelling
from letztools.data import DATA, records, sources
from letztools.lod import Dictionary
from letztools.orthography import OrthographyGuide

# Confirmed against the live service with tools/compare_live.py.
EXPECTED_PARAGRAPH = [('den', 'n_rule', ['de']), ('Buhc', 'spelling', ['Buch']), ('dann', 'n_rule', ['da']),
                      ('kommen', 'n_rule', ['komme']), ('hu', 'n_rule', ['hunn']), ('verschidden', 'n_rule', ['verschidde']),
                      ('den', 'n_rule', ['de'])]
ENTRY = Path(__file__).resolve().parents[1] / 'skills' / 'luxembourgish-writing' / 'scripts' / 'letztools.py'
SUMMARY = json.loads((DATA / 'SOURCES.json').read_text(encoding='utf-8'))['sources']


def run(*args, stdin=None):
    """The command as an installed host runs it: no site-packages, no environment."""
    done = subprocess.run([sys.executable, '-I', '-S', str(ENTRY), *args], input=stdin, capture_output=True, text=True, encoding='utf-8')
    return done.returncode, json.loads(done.stdout)


def test_every_bundled_file_is_listed_small_and_of_a_portable_type():
    listed = {name for source in SUMMARY.values() for name in source['bundled_files']} | {'SOURCES.json'}
    present = {path.name for path in DATA.iterdir()}
    assert present == listed
    for path in DATA.iterdir():
        assert path.suffix in {'.txt', '.json'} and path.stat().st_size <= 4_000_000, path.name
    for source in SUMMARY.values():
        assert source['publisher'] and source['sha256'] and source['bundled_bytes'] > 0


def test_word_list_is_complete_and_matches_its_summary():
    words = spelling.word_list()
    info = SUMMARY['spellchecker']
    assert len(words.plain) + len(words.flags) == info['forms'] > 300_000
    assert info['without_metadata'] == 0 and info['rejected_by_service'] == 0
    kinds = {flag[:1] for flags in words.flags.values() for flag in flags}
    assert kinds == {'a', 'r', 'p', 'c', 'C'}                     # the service's answers and nothing else
    assert sum(any(f[:1] == 'a' for f in flags) for flags in words.flags.values()) == info['n_rule_applicable']
    assert sum('p' in flags for flags in words.flags.values()) == info['previous_word_exceptions'] < 50
    assert sum('c' in flags for flags in words.flags.values()) == info['capitalised_without_n_rule'] < 1000
    for word, variant in [('dann', 'da'), ('hunn', 'hu'), ('kommen', 'komme'), ('Orangen', 'Orangë')]:
        assert words.exact(word)['n_rule_applicable'] and words.exact(word)['n_rule_variant'] == variant
        assert words.exact(variant)['n_rule_reversible'] and words.exact(variant)['n_rule_variant'] == word
    assert words.exact('den')['n_rule_variant'] == 'de' and not words.exact('de')['n_rule_reversible']   # «de» is also a pronoun
    # The service names «auszetippe» as the n-rule form of «auszetippen» and still does not accept it.
    assert words.exact('auszetippen')['n_rule_variant'] == 'auszetippe' and not words.accepts('auszetippe')
    # Capitalised: «Dësen» has the forms of «dësen», «Hien» has none, «Se» has an answer of its own.
    assert words.metadata('Dësen')['n_rule_variant'] == 'Dëse' and not words.metadata('Hien')['n_rule_applicable']
    assert words.metadata('Se')['n_rule_variant'] == 'Sen' and not words.exact('se')['n_rule_reversible']


def test_dictionary_files_parse_line_by_line_and_as_whole_json():
    ids = [entry['id'] for entry in records('lod')]
    assert len(ids) == len(set(ids)) == SUMMARY['lod']['entries'] > 30_000
    tables = list(records('lod-tables'))
    assert sum(t['kind'] == 'verb' for t in tables) == SUMMARY['lod-tables']['verb_tables']
    assert sum(t['kind'] == 'adjective' for t in tables) == SUMMARY['lod-tables']['adjective_tables']
    assert len({t['id'] for t in tables} - set(ids)) <= 10       # LOD publishes a few tables without an article
    assert isinstance(json.loads((DATA / 'lod-7.json').read_text(encoding='utf-8')), list)
    assert sources('lod')['licence'] == 'cc-zero' and sources('lod')['bundled_on']


def test_guide_has_every_numbered_section_in_order():
    bundle = json.loads((DATA / 'orthography.json').read_text(encoding='utf-8'))
    numbers = [s['section'] for s in bundle['sections']]
    assert len(numbers) == len(set(numbers)) == SUMMARY['guide']['sections'] == 183
    assert numbers[0] == '1' and numbers[-1] == '10.5.2'
    key = lambda number: [int(part) for part in number.split('.')]
    assert numbers == sorted(numbers, key=key)
    assert bundle['source']['sha256'] == SUMMARY['guide']['sha256']
    rule = OrthographyGuide().rule('6.1.1')
    assert rule['printed_page'] == 47 and rule['pdf_page'] == 49 and 'de 5. Abrëll' in rule['text']
    assert 'hu si oder hunn si' in OrthographyGuide().rule('6.2.1')['text']
    assert OrthographyGuide().search('n-Reegel')['hits'][0]['section'].startswith('6')


def test_check_reports_spelling_and_n_rule_in_a_real_paragraph():
    text = ('Gudde Moien,\n\nech hunn den Buhc gëschter kritt an dann kommen mir muer. '
            'Mir hu sech gefreet an hunn si gesinn. Ech hu verschidden E-Mailen un den Yves geschéckt.')
    code, result = run('check', '--file', '-', '--offsets', stdin=text)
    assert code == 0 and result['status'] == 'ok' and 'text' not in result
    found = [(f['text'], f['type'], f['suggestions'][:1]) for f in result['findings']]
    assert found == EXPECTED_PARAGRAPH
    assert all(text[f['start']:f['end']] == f['text'] for f in result['findings'])
    assert 'cc-zero' in result['source'] and SUMMARY['spellchecker']['resource_published'] in result['source']
    assert set(result) == {'source', 'status', 'word_occurrences', 'findings', 'findings_total'}
    code, plain = run('check', '--file', '-', stdin=text)
    assert 'start' not in plain['findings'][0] and plain['findings_total'] == len(EXPECTED_PARAGRAPH)
    code, clean = run('check', '--text', 'Ech hunn e Buch kaaft.')
    assert code == 0 and clean['findings'] == [] and clean['word_occurrences'] == 5


def test_lookup_forms_and_rules_commands_on_real_data():
    code, book = run('lookup', 'Buch')
    assert code == 0 and book['entries'][0]['id'] == 'BUCH1' and 'livre' in book['entries'][0]['meanings'][0]['translations']['fr']['terms']
    assert book['view'].startswith('compact')
    code, french = run('lookup', 'réunion', '--language', 'fr')
    assert code == 0 and any(e['lemma'] in {'Reunioun', 'Versammlung'} for e in french['entries'])
    code, dutch = run('lookup', 'boek', '--language', 'nl')
    assert code == 0 and dutch['entries'][0]['lemma'] == 'Buch'
    code, verb = run('forms', 'goen')
    assert code == 0 and verb['entries'][0]['conjugation'][0]['table']['indicative']['present']['p3'] == 'geet'
    code, inflected = run('forms', 'geet')
    assert code == 0 and inflected['entries'][0]['lemma'] == 'goen'
    code, adjective = run('forms', 'schéin')
    assert code == 0 and adjective['entries'][0]['declension']
    code, rules = run('rules', 'Bindestréch', '--limit', '2')
    assert code == 0 and len(rules['hits']) == 2
    code, rule = run('rule', '6.2.1')
    assert code == 0 and rule['heading'].startswith('Viru si')
    code, several = run('lookup', 'Haus', 'Rapport', 'Xqzzy')
    assert code == 0 and [r['status'] for r in several['results']] == ['ok', 'ok', 'not_found'] and 'LOD' in several['source']
    assert [r['entries'][0]['lemma'] for r in several['results'][:2]] == ['Haus', 'Rapport']
    code, tables = run('forms', 'goen', 'kafen')
    assert code == 0 and [r['entries'][0]['lemma'] for r in tables['results']] == ['goen', 'kafen']
    code, usage = run('examples', 'am Kader vun', '--limit', '3')
    assert code == 0 and len(usage['examples']) == 3 and usage['total_matches'] > 3
    assert all('am kader vun' in row['text'].casefold() for row in usage['examples'])
    code, synonyms = run('lookup', 'Aarbechtsdag', '--full')
    assert synonyms['entries'][0]['other_synonyms'] == [{'term': 'Wierteg', 'register': ['VEREELZT']}]
    code, missing = run('lookup', 'Xqzzy')
    assert code == 0 and missing['status'] == 'not_found'
    code, invalid = run('rule', 'abc')
    assert code == 1 and invalid['status'] == 'invalid_request'


def test_dual_auxiliary_verbs_and_usage_infoboxes_are_preserved():
    code, dual = run('forms', 'fléien', 'abriechen')
    assert code == 0
    for item in dual['results']:
        auxiliaries = {c['table']['auxiliaryVerb'] for c in item['entries'][0]['conjugation']}
        assert auxiliaries == {'hunn', 'sinn'}, item['query']
    code, note = run('lookup', 'Äerdbier')
    assert code == 0
    boxes = note['entries'][0].get('infoboxes', [])
    assert boxes and any('Äerdbier, wann et' in block['text'] for box in boxes for block in box.get('text', []))
    code, place = run('lookup', 'Aalt Geriicht')
    assert code == 0
    place_boxes = place['entries'][0].get('infoboxes', [])
    assert any("D'Aalt Geriicht" in block['text'] for box in place_boxes for block in box.get('text', []))


def test_dictionary_keeps_homographs_and_finds_inflected_forms():
    lod = Dictionary()
    assert len([e for e in lod.lookup('an')['entries'] if e['lemma'] == 'an']) >= 2
    assert lod.lookup('Bicher')['entries'][0]['lemma'] == 'Buch'
    assert lod.lookup('gaangen')['entries'][0]['lemma'] == 'goen'
    assert lod.lookup('house', language='en')['entries'][0]['lemma'] == 'Haus'


@pytest.mark.parametrize('command', [['check', '--text', 'Ech hunn den Buhc.'], ['lookup', 'Haus'], ['forms', 'kafen'],
                                     ['examples', 'Haus'], ['rules', 'Komma']])
def test_commands_never_open_a_network_connection(command):
    probe = ('import socket, sys, runpy\n'
             'def refuse(*a, **k): raise AssertionError("network access attempted")\n'
             'socket.socket = socket.create_connection = socket.getaddrinfo = refuse\n'
             f'sys.argv = [{str(ENTRY)!r}, *{command!r}]\n'
             f'runpy.run_path({str(ENTRY)!r}, run_name="__main__")\n')
    done = subprocess.run([sys.executable, '-I', '-S', '-c', probe], capture_output=True, text=True, encoding='utf-8')
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)['status'] == 'ok'


def test_file_input_keeps_offsets_and_long_reports_are_capped(tmp_path):
    draft = tmp_path / 'draft.txt'
    draft.write_bytes('\ufeffMoien,\r\n\r\nech hunn den Buhc.\r\n'.encode('utf-8'))
    text = draft.read_bytes().decode('utf-8-sig')
    code, result = run('check', '--file', str(draft), '--offsets')
    assert code == 0 and [(f['text'], text[f['start']:f['end']]) for f in result['findings']] == [('den', 'den'), ('Buhc', 'Buhc')]
    code, many = run('check', '--file', '-', '--max-findings', '3', stdin='Buhc ' * 500)
    assert code == 0 and len(many['findings']) == 3 and many['findings_total'] == 500 and 'first 3 of 500' in many['note']
    code, binary = run('check', '--file', str(ENTRY.parents[1] / 'assets' / 'letztools-icon-on-light-48.png'))
    assert code == 1 and binary['status'] == 'invalid_request'


def test_the_check_is_the_service_word_for_word():
    # What spellchecker.lu marks, whether or not the guide allows the spelling (6.1.1, 6.1.2.2, 6.1.2.4, 6.2.1, 6.4).
    marked = {'Ech hunn en Job fonnt.': ['en'], 'De Wäin gëtt gedronk.': ['Wäin'], 'Mir hu si gesinn.': ['hu'],
              'Zu Lëntgen brennt et.': ['Lëntgen'], 'Et läit e Rendez-vous am Kalenner.': ['Rendez', 'vous'],
              'Mir mussen dat auszetippe fir muer.': ['auszetippe'], 'Hien kënnt muer.': [], 'hien kënnt muer.': ['hien'],
              'Mir wollte froe, wéini et ufänkt.': [], 'Ech kommen de Dënschdeg.': [], 'Mir hunn si gesinn.': []}
    for text, expected in marked.items():
        code, result = run('check', '--text', text)
        assert code == 0 and [f['text'] for f in result['findings']] == expected, (text, result['findings'])


def test_guide_chapters_are_the_bundled_text():
    folder = DATA.parent / 'references' / 'orthography'
    files = sorted(folder.iterdir())
    assert [path.name[:2] for path in files] == [f'{n:02d}' for n in range(1, 11)]
    chapters = '\n'.join(path.read_text(encoding='utf-8') for path in files)
    sections = json.loads((DATA / 'orthography.json').read_text(encoding='utf-8'))['sections']
    for section in sections:
        assert f"{section['section']} {section['heading']}" in chapters and section['text'] in chapters, section['section']
    skill = (DATA.parent / 'SKILL.md').read_text(encoding='utf-8')
    for path in files:
        assert f'`{path.name}`' in skill and f'| {round(path.stat().st_size / 1000)} KB |' in skill, path.name


def test_guide_contents_and_section_search_on_real_data():
    code, chapter = run('contents', '6')
    assert code == 0 and chapter['sections'][0].startswith('6 ') and any(line.startswith('6.2.1 ') for line in chapter['sections'])
    code, found = run('rules', '6.2.1')
    assert code == 0 and found['hits'][0]['section'] == '6.2.1' and isinstance(found['source'], str)
    code, capitals = run('rules', 'Groussschreiwung')
    assert code == 0 and capitals['hits'][0]['section'].startswith('8')
