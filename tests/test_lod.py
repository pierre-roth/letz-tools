"""Dictionary search on a few invented entries in LOD's bundled format; no network."""
import json

import pytest

from conftest import json_lines, write_bundle
from letztools.lod import Dictionary


def entry(lod_id, lemma, pos='SUBST', meanings=(), **facts):
    structure = {'pos': pos, **{k: v for k, v in facts.items() if k in ('gender', 'plural', 'past_participle', 'auxiliary')},
                 'units': [{'meanings': list(meanings)}]}
    return {'id': lod_id, 'lemma': lemma, 'structures': [structure], **{k: v for k, v in facts.items() if k in ('n_rule_form', 'infoboxes')}}


def meaning(mid, de=None, fr=None, en=None, examples=(), **more):
    translations = {lang: [['t', term] for term in terms] for lang, terms in (('de', de), ('fr', fr), ('en', en)) if terms}
    return {'id': mid, 'translations': translations, 'examples': [{'text': e} for e in examples], **more}


ENTRIES = [
    entry('BUCH1', 'Buch', gender='N', plural=[{'form': 'Bicher'}], meanings=[
        meaning('BUCH1UNI1', de=['Buch'], fr=['livre'], en=['book'], examples=['e spannend Buch'], number='1'),
        meaning('BUCH1UNI2', de=['Buch führen über'], fr=['tenir les comptes de'], expression=['Buch féieren iwwer'], number='2')]),
    entry('BUCH2', 'Buch', gender='F', meanings=[meaning('BUCH2UNI1', de=['Buche'], fr=['hêtre'], en=['beech'])]),
    entry('BUCHEN1', 'buchen', pos='VRB', n_rule_form='buche', past_participle=['gebucht'], auxiliary=['hunn'],
          meanings=[meaning('BUCHEN1UNI1', de=['buchen'], fr=['réserver'], en=['to book'])]),
    entry('BUCHHALTER1', 'Buchhalter', gender='M', meanings=[meaning('BUCHHALTER1UNI1', de=['Buchhalter'], fr=['comptable'], en=['accountant', 'bookkeeper'])]),
    entry('GOEN1', 'goen', pos='VRB', n_rule_form='goe', past_participle=['gaangen', 'gaang'],
          meanings=[meaning('GOEN1UNI1', de=['gehen'], fr=['aller'], en=['to go'])]),
    entry('LIVRET1', 'Livret', gender='M', meanings=[meaning('LIVRET1UNI1', de=['Sparbuch'], fr=["livret d'épargne"], en=['savings book'])]),
    entry('HUNN1', 'hunn', pos='VRB', n_rule_form='hu', meanings=[meaning('HUNN1UNI1', de=['haben'], en=['to have'])]),
    entry('HU1', 'hu', pos='INTERJ', meanings=[meaning('HU1UNI1', de=['hü'])]),
    entry('WUERT1', 'Wuert', gender='N', meanings=[
        meaning('WUERT1UNI1', de=['Wort'], en=['word'], number='1', plural=[{'form': 'Wierder'}]),
        meaning('WUERT1UNI2', de=['Wort'], en=['saying'], number='2', plural=[{'form': 'Wuerten'}], declension='nëmmen am Pluriel')]),
    entry('STROOSS1', 'Strooss', gender='F', meanings=[meaning('STROOSS1UNI1', de=['Straße'], fr=["l'avenue"], en=['street'])]),
    entry('BUCHSTAF1', 'Buchstaf', gender='M', meanings=[
        meaning('BUCHSTAF1UNI1', de=['Buchstabe'], en=['letter']),
        meaning('BUCHSTAF1UNI2', de=['nach dem Buchstaben'], en=['by the book'], expression=['nom Buchstaf'], register='familiär')]),
]
TABLES = [
    {'id': 'GOEN1', 'kind': 'verb', 'model': 'GOEN1', 'table': {
        'infinitive': 'goen', 'pastParticiple': 'gaangen / gaang',
        'indicative': {'present': {'p1': 'ginn', 'p2': 'gees', 'p3': 'geet'}, 'presentPerfect': {'p1': 'si gaangen / gaang'}},
        'imperative': {'present': {'p2': 'géi!'}}}},
]


@pytest.fixture
def lod(tmp_path):
    write_bundle(tmp_path, {'lod': {'lod-1.json': json_lines(ENTRIES[:3]), 'lod-2.json': json_lines(ENTRIES[3:])},
                            'lod-tables': {'forms-1.json': json_lines(TABLES)}})
    return Dictionary(tmp_path)


def test_bundled_files_are_valid_json_as_a_whole(lod, tmp_path):
    assert [e['id'] for e in json.loads((tmp_path / 'lod-1.json').read_text(encoding='utf-8'))] == ['BUCH1', 'BUCH2', 'BUCHEN1']


def test_exact_lemma_keeps_every_homograph_first(lod):
    result = lod.lookup('Buch', limit=1)
    assert result['status'] == 'ok' and result['source']['resource_published'] == '2025-12-31'
    assert [e['id'] for e in result['entries']] == ['BUCH1', 'BUCH2']           # both, beyond the limit
    first = result['entries'][0]
    assert first['pos'] == 'SUBST+N' and first['matched_as'] == 'lemma'
    assert first['meanings'][0]['translations']['fr'] == {'terms': ['livre']}
    assert first['meanings'][0]['examples'] == [{'text': 'e spannend Buch'}]
    assert first['links']['entry'] == 'https://lod.lu/artikel/BUCH1'
    assert result['total_matches'] == 5                                         # the verb and the compounds follow


def test_capitalisation_inflected_forms_and_expressions_are_found(lod):
    assert [e['matched_as'] for e in lod.lookup('buch')['entries'][:2]] == ['lemma (different capitalisation)'] * 2
    assert [(e['id'], e['matched_as']) for e in lod.lookup('Bicher')['entries']] == [('BUCH1', 'inflected form')]
    assert [(e['id'], e['matched_as']) for e in lod.lookup('buche')['entries']] == [('BUCHEN1', 'inflected form')]
    assert [(e['id'], e['matched_as']) for e in lod.lookup('geet')['entries']] == [('GOEN1', 'inflected form')]
    assert [(e['id'], e['matched_as']) for e in lod.lookup('géi')['entries']] == [('GOEN1', 'inflected form')]
    assert lod.lookup('Buch féieren iwwer')['entries'][0]['matched_as'] == 'expression'


def test_translation_search_ranks_exact_terms_first(lod):
    assert [e['id'] for e in lod.lookup('livre', language='fr')['entries']] == ['BUCH1']      # not «livret»
    # Exact terms first («book», «to book»), then short terms containing it, idioms and marked register last.
    result = lod.lookup('book', language='en')
    assert [e['id'] for e in result['entries']] == ['BUCH1', 'BUCHEN1', 'LIVRET1', 'BUCHSTAF1']
    assert [m.get('matches_search', False) for m in result['entries'][0]['meanings']] == [True, False]
    assert [m.get('matches_search', False) for m in result['entries'][3]['meanings']] == [False, True]
    limited = lod.lookup('book', language='en', limit=2)
    assert [e['id'] for e in limited['entries']] == ['BUCH1', 'BUCHEN1'] and limited['total_matches'] == 4
    assert lod.lookup('Buch', language='de')['entries'][0]['id'] == 'BUCH1'
    assert lod.lookup('Buch', language='fr')['status'] == 'not_found'


def test_accents_apostrophes_and_sharp_s_are_matched_as_written_in_lod(lod):
    assert lod.lookup('Bu\u0308cher', language='de')['query'] == 'Bücher'                 # composed for the search
    assert lod.lookup('l’avenue', language='fr')['entries'][0]['id'] == 'STROOSS1'
    assert lod.lookup('Strasse', language='de')['entries'][0]['id'] == 'STROOSS1'
    assert lod.lookup('STRAßE', language='de')['entries'][0]['id'] == 'STROOSS1'


def test_not_found_is_a_search_result_not_a_verdict(lod):
    result = lod.lookup('Xylofon')
    assert result['status'] == 'not_found' and result['entries'] == [] and 'not proof' in result['note']


def test_forms_returns_lod_tables_and_plurals_without_generating(lod):
    verb = lod.forms('goen')
    entry, = verb['entries']
    assert entry['conjugation'][0]['table']['indicative']['present']['p3'] == 'geet'
    assert entry['n_rule_form'] == 'goe' and entry['has_forms'] and verb['person_labels']['p3'] == 'hien/si/hatt'
    noun = lod.forms('Buch')
    assert [e['id'] for e in noun['entries']] == ['BUCH1', 'BUCH2'] and noun['match_selection'] == 'exact_lemma'
    assert noun['entries'][0]['plural'] == [{'form': 'Bicher'}] and noun['entries'][0]['conjugation'] == []
    assert noun['entries'][1]['has_forms'] is False
    assert lod.forms('geet')['match_selection'] == 'inflected_form'
    assert lod.forms('Buch')['total_matches'] == 2                              # not the verb or the compounds
    # «hu» is a word of its own and the n-rule form of «hunn»: both are returned.
    assert [(e['id'], e['matched_as']) for e in lod.forms('hu')['entries']] == [('HU1', 'lemma'), ('HUNN1', 'inflected form')]
    word, = lod.forms('Wuert')['entries']
    assert word['plural'] == [{'form': 'Wierder', 'senses': ['1']}, {'form': 'Wuerten', 'senses': ['2']}] and word['has_forms']
    assert word['sense_notes'] == [{'sense': '2', 'note': 'nëmmen am Pluriel'}]
    assert lod.lookup('Wierder')['entries'][0]['id'] == 'WUERT1'
    assert lod.forms('BUCHEN1')['entries'][0]['matched_as'] == 'entry id'
    assert lod.forms('NOPE9')['status'] == 'not_found'
    assert lod.forms('BUCH2')['entries'][0]['id'] == 'BUCH2' and lod.forms('GOEN1')['entries'][0]['has_forms']


def test_invalid_requests_raise(lod):
    for call in (lambda: lod.lookup(' '), lambda: lod.lookup('Buch', language='xx'), lambda: lod.lookup('Buch', limit=0),
                 lambda: lod.lookup('Buch', limit=True), lambda: lod.forms('')):
        with pytest.raises(ValueError):
            call()


def test_missing_or_unreadable_data_is_unavailable(tmp_path):
    assert Dictionary(tmp_path).lookup('Buch')['status'] == 'unavailable'
    assert Dictionary(tmp_path).forms('BUCH1')['status'] == 'unavailable'
    good = {'lod': {'lod-1.json': json_lines(ENTRIES[:3]), 'lod-2.json': json_lines(ENTRIES[3:])},
            'lod-tables': {'forms-1.json': json_lines(TABLES)}}
    write_bundle(tmp_path, good)
    assert Dictionary(tmp_path).lookup('Buch')['status'] == 'ok'
    (tmp_path / 'lod-2.json').unlink()                                           # a missing part is not «not found»
    for result in (Dictionary(tmp_path).lookup('Buch'), Dictionary(tmp_path).lookup('Xylofon'), Dictionary(tmp_path).forms('goen')):
        assert result['status'] == 'unavailable' and result['entries'] == [] and 'Reinstall' in result['error']
    write_bundle(tmp_path, {**good, 'lod': {'lod-1.json': '[\n{"id": "BUCH1", "lemma": "Buch"\n]\n'}})
    damaged = Dictionary(tmp_path).lookup('Buch')
    assert damaged['status'] == 'unavailable' and 'Reinstall' in damaged['error']
    write_bundle(tmp_path, {**good, 'lod': {'lod-1.json': '[\n["BUCH1"]\n]\n'}})   # valid JSON of the wrong shape
    assert Dictionary(tmp_path).lookup('BUCH1')['status'] == 'unavailable'
    (tmp_path / 'SOURCES.json').write_text('{"sources": []}', encoding='utf-8')
    assert Dictionary(tmp_path).lookup('Buch')['status'] == 'unavailable'


def test_examples_are_found_across_entries_by_their_wording(lod, tmp_path):
    entries = ENTRIES + [
        entry('LIESEN1', 'liesen', pos='VRB', meanings=[
            meaning('LIESEN1UNI1', de=['lesen'], examples=['ech liesen e spannend Buch iwwer Lëtzebuerg', 'hie liest gär']),
            meaning('LIESEN1UNI2', de=['vorlesen aus'], expression=['liesen aus'], examples=['si liest aus engem Buch vir'], register=['EGS'])])]
    write_bundle(tmp_path, {'lod': {'lod-1.json': json_lines(entries)}, 'lod-tables': {'forms-1.json': json_lines(TABLES)}})
    lod = Dictionary(tmp_path)
    found = lod.examples('buch')
    assert found['status'] == 'ok' and found['total_matches'] == 3
    assert [(e['text'], e['entry']) for e in found['examples']] == [
        ('e spannend Buch', 'Buch'), ('si liest aus engem Buch vir', 'liesen'), ('ech liesen e spannend Buch iwwer Lëtzebuerg', 'liesen')]
    assert found['examples'][1]['expression'] == ['liesen aus'] and found['examples'][1]['means'] == {'de': ['vorlesen aus']}
    assert found['examples'][1]['sense_register'] == ['EGS'] and 'means' not in found['examples'][0]
    assert [e['text'] for e in lod.examples('spannend Buch', limit=1)['examples']] == ['e spannend Buch']
    assert lod.examples('Buc')['status'] == 'not_found' and 'not proof' in lod.examples('Buc')['note']     # whole words only
    for call in (lambda: lod.examples(' '), lambda: lod.examples('Buch', limit=0)):
        with pytest.raises(ValueError):
            call()
    assert Dictionary(tmp_path / 'absent').examples('Buch')['status'] == 'unavailable'


def test_a_word_with_an_entry_returns_that_entry_and_translation_notes_are_searched(lod, tmp_path):
    assert [e['id'] for e in lod.lookup('Buch', exact_first=True)['entries']] == ['BUCH1', 'BUCH2']
    assert len(lod.lookup('Buch')['entries']) > 2 and lod.lookup('Buch', exact_first=True)['total_matches'] > 2
    assert [e['id'] for e in lod.lookup('Buchh', exact_first=True)['entries']] == ['BUCHHALTER1']     # nothing exact: related entries
    dear = entry('LEIF1', 'léif', pos='ADJ', meanings=[{'id': 'LEIF1UNI1', 'translations': {'de': [['t', 'lieb'], ['c', 'sehr geehrt']]}}])
    write_bundle(tmp_path, {'lod': {'lod-1.json': json_lines(ENTRIES + [dear])}, 'lod-tables': {'forms-1.json': json_lines(TABLES)}})
    found = Dictionary(tmp_path).lookup('sehr geehrt', language='de')
    assert [(e['id'], e['matched_as']) for e in found['entries']] == [('LEIF1', 'note on a translation')]
    assert Dictionary(tmp_path).lookup('lieb', language='de')['entries'][0]['matched_as'] == 'translation'


def test_batched_lookup_and_forms_match_single_calls_and_compact_keeps_infobox_notes(lod, tmp_path):
    from letztools.cli import compact_lookup
    assert lod.lookup_many(['Buch', 'geet', 'Xylofon']) == [lod.lookup(q) for q in ('Buch', 'geet', 'Xylofon')]
    assert lod.lookup_many(['book', 'street'], language='en', limit=2) == [
        lod.lookup(q, language='en', limit=2) for q in ('book', 'street')]
    assert lod.forms_many(['goen', 'BUCH1', 'NOPE9']) == [lod.forms(q) for q in ('goen', 'BUCH1', 'NOPE9')]
    assert len(lod.lookup_many(q for q in ('Buch', 'geet'))) == len(lod.forms_many(iter(['goen', 'Buch']))) == 2
    noted = entry('NOTE1', 'Test', infoboxes=[
        {'label': 'usage', 'text': [{'lang': 'lb', 'text': 'A helpful note.'}]},
        {'label': 'grammar', 'notes': [{'type': 'townNRule'}]},
        {'label': 'variants', 'lists': [{'type': 'variant', 'items': [{'links': [{'id': 'X1', 'lemma': 'X'}]}]}]},
    ])
    write_bundle(tmp_path, {'lod': {'lod-1.json': json_lines(ENTRIES + [noted])}, 'lod-tables': {'forms-1.json': json_lines(TABLES)}})
    comp = compact_lookup(Dictionary(tmp_path).lookup('Test'))
    boxes = comp['entries'][0]['infoboxes']
    assert [b['label'] for b in boxes] == ['usage']         # a remark that the data gives as a bare code only says nothing
    assert all('lists' not in b for b in boxes)

