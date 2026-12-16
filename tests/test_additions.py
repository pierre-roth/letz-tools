"""What 0.4 adds to 0.3.0: batches, forgiving searches, translated passages, and the pages beside the guide."""
import json
import re
import subprocess
import sys
from pathlib import Path

ENTRY = Path(__file__).resolve().parents[1] / 'skills' / 'letz-tools' / 'scripts' / 'letztools.py'
SKILL = ENTRY.parents[1]
PAGES = SKILL / 'references'


def run(*args, stdin=None):
    done = subprocess.run([sys.executable, '-I', '-S', str(ENTRY), *args], capture_output=True, text=True, encoding='utf-8', input=stdin)
    return json.loads(done.stdout)


def test_check_takes_text_directly_and_says_what_it_covers():
    direct = run('check', 'Ech', 'hunn', 'den', 'Buch.')
    assert direct == run('check', '--text', 'Ech hunn den Buch.') == run('check', '--file', '-', stdin='Ech hunn den Buch.')
    assert [finding['text'] for finding in direct['findings']] == ['den'] and 'no findings does not mean correct' in direct['scope']
    for passes in ('Ech hunn de Buch gelies.', "Mir geet muer an d'Schoul.", 'Ech schécken Iech eng Email.', 'Ech hunn de Auto gewäsch.'):
        assert run('check', passes)['findings'] == [], passes                       # SKILL.md says these pass
    assert [f['text'] for f in run('check', 'E Rendez-vous. Si hu sech gefreet. Si hunn sech gefreet.')['findings']] == ['Rendez', 'vous', 'hu']


def test_many_words_come_in_short_rows_with_an_example_and_fit_one_reply():
    words = 'umellen kréien Buch goen Rapport schéin Betreff annexéieren'.split()
    rows = {row['query']: row['entries'] for row in run('lookup', *words)['results']}
    assert list(rows) == words and all('meanings' not in entry for entries in rows.values() for entry in entries)
    assert ' | ' in rows['umellen'][0]['senses'][0] and rows['umellen'][0]['past_participle'] == ['ugemellt']
    assert rows['kréien'][0]['past_participle'] == ['kritt']                        # to get, before to crow
    assert rows['goen'][0]['senses_total'] > len(rows['goen'][0]['senses'])
    assert 'without a sense' in rows['Betreff'][0]['note'] and rows['annexéieren'][0]['see'] == ['annektéieren']
    assert 'meanings' in run('lookup', 'Buch')['entries'][0] and 'senses' in run('lookup', 'Buch', '--brief')['entries'][0]
    many = ('Haus Buch goen schéin kafen Rapport Demande Ufro Schoul Kand Auto Strooss Stad Land Leit Zäit Joer Dag Mount Woch Aarbecht Geld '
            'Waasser Iessen Drénken Papp Mamm Brudder Schwëster Frënd Hond Kaz Bam Blumm Sonn Mound Stär Himmel Feier Loft Bierg Floss').split()
    batch = run('lookup', *many)
    assert [row['query'] for row in batch['results']] + batch.get('not_shown', []) == many and len(json.dumps(batch, ensure_ascii=False)) < 40_000
    assert list(run('forms', 'ausstierwen', '--brief')['entries'][0]['conjugation'][0]['table']['indicative']['present']) == ['p3', 'p4', 'p5', 'p6']
    table = run('forms', 'goen', '--brief')['entries'][0]['conjugation'][0]['table']['indicative']['present']
    assert table == 'ginn, gees, geet, ginn, gitt, ginn'


def test_short_rows_lose_no_sense_and_no_plural():
    euro = run('lookup', 'Euro', '--brief')['entries'][0]['senses']
    assert '(plural: Euro)' in euro[0] and '(plural: Euroen)' in euro[1]                     # the currency and the coins
    assert 'year seven of the school system' in run('lookup', 'Septième', '--brief')['entries'][0]['senses'][0]
    from letztools import cli, lod
    from letztools.data import records
    for entry in records('lod'):
        shown = lod._present(entry)
        facts = shown['grammar'] + shown['meanings'][:cli.MAX_MEANINGS]
        wanted = [item['form'] + (' (rare)' if item.get('rare') else '') if 'form' in item else item['note'] for fact in facts for item in fact.get('plural', [])]
        wanted += [term for sense in shown['meanings'][:cli.MAX_MEANINGS] for key in cli.COMPACT_LANGUAGES for term in sense['translations'].get(key, {}).get('terms', [])]
        wanted += [text for fact in facts for key in ('declension', 'register') for text in fact.get(key, [])]
        row = cli.brief_lookup({'language': 'lb', 'entries': [shown], 'source': {}})['entries'][0]
        text = json.dumps(row, ensure_ascii=False).replace('\\"', '"')
        assert all(item in text for item in wanted), entry['lemma']
        assert all(line.split(' | ')[0].strip() for line in row['senses']), entry['lemma']


def test_the_guide_search_prefers_the_word_itself():
    for word, section in (('Kanner', '4.4.2'), ('Fëscher', '2.2.3'), ('Course', '7.2.4.2'), ('Uried', '8.7.5')):
        assert run('rules', word, '--limit', '1')['hits'][0]['section'] == section, word
    assert '8.7.4' in [hit['section'] for hit in run('rules', 'Uried')['hits']]               # «D'Urieden»


def test_a_word_lod_lacks_leads_on():
    missing = run('lookup', 'siezen')
    assert run('lookup', 'to postpone')['is_a_translation_of'] == run('lookup', 'postpone')['is_a_translation_of'] != {}
    assert missing['status'] == 'not_found' and missing['is_a_translation_of']['de'] == ['dierzen'] and missing['spellchecker_accepts'] is False


def test_examples_find_other_forms_and_separated_words_and_say_so():
    results = {result['query']: result for result in run('examples', 'am Viraus', 'am Voraus', 'plënneren', 'Gréiss', 'eis duzen', '--limit', '12')['results']}
    assert results['am Viraus']['total_matches'] >= 5 and results['am Voraus'] == {
        'status': 'not_found', 'query': 'am Voraus', 'examples': [], 'total_matches': 0, 'note': results['am Voraus']['note']}
    assert [row['text'] for row in run('examples', 'Kanner', '--limit', '3')['examples']][2] == 'aus Kanner gëtt Leit'          # in several entries, at its first place
    assert run('lookup', 'versoff(en)')['entries'][0]['lemma'] == 'versoffen'
    assert any(row.get('form') == 'geplënnert' for row in run('examples', 'plënneren', '--limit', '50')['examples'])
    assert not any(' grouss ' in f" {row['text']} " for row in results['Gréiss']['examples'])          # «Gréiss» is «Grouss», not «grouss»
    assert results['eis duzen']['total_matches'] == 0 and 'near each other' in results['eis duzen']['not_as_typed']
    assert 'duzen eis' in results['eis duzen']['examples'][0]['text']
    assert 'd’Ënnerlagen am Original' in run('examples', 'Original Ënnerlagen')['examples'][0]['text'].replace("'", '’')


def foreign(language, *terms):
    """The first entries for each term, the way it was found, and its result."""
    results = run('lookup', *terms, '--language', language, '--brief')
    return {result['query']: ([entry['lemma'] for entry in result['entries']], result) for result in results.get('results', [results])}


def test_a_foreign_term_is_found_in_another_form():
    first = {
        'fr': {'pièces justificatives': 'Beleeg', 'employés communaux': 'Gemengebeamten', "demande d'emploi": 'Kandidatur', 'baux': 'Bail', 'jours fériés': 'Feierdag'},
        'de': {'Rechnungen': 'Facture', 'Konten': 'Kont', 'öffentliche Ausschreibung': 'Soumissioun'},
        'en': {'invoices': 'Facture', 'illnesses': 'Krankheet', 'lives': 'Liewen', 'theses': 'Thees'},
        'pt': {'contratos': 'Vertrag'}, 'nl': {'contracten': 'Vertrag'}}
    for language, wanted in first.items():
        assert {term: lemmas[0] for term, (lemmas, _) in foreign(language, *wanted).items()} == wanted
    entry = foreign('fr', 'pièces justificatives')['pièces justificatives'][1]['entries'][0]
    assert entry['matched_as'] == 'translation in another form: pièce justificative'
    assert foreign('fr', 'facture')['facture'][1]['entries'][0]['matched_as'] == 'translation'


def test_another_form_is_the_same_words_and_nothing_less():
    for language, terms in {'fr': ('contrat de bail', 'verre de vin', 'pompe à chaleur', 'le la', 'peux', 'souri', 'bac-5'), 'en': ('no fees', 'not as', 'glass of wine', 'door to door', 'C++'), 'de': ('Halter', 'kann', 'Beck')}.items():
        for term, (lemmas, result) in foreign(language, *terms).items():
            assert lemmas == [] and 'main word' in result['note'], term
    # What is found as typed stays exactly as it was.
    assert foreign('en', 'in charge')['in charge'][0] == ['verantwortlech', 'zoustänneg', 'leeden', 'responsabel']
    assert foreign('nl', 'balen')['balen'][0] == ['Flemm']
    # One word's result does not depend on the others in the call.
    for language, terms in {'en': ('loudspeakers', 'speakers', 'telephones', 'phones', 'is', 'uses'), 'de': ('Fristverlängerung', 'Fristen')}.items():
        together = foreign(language, *terms)
        assert all(foreign(language, term)[term][0] == together[term][0] for term in terms)


def test_translated_passages_in_another_form_say_so():
    pump = run('examples', 'pompe à chaleur', '--language', 'fr')
    assert 'Wärmepompel' in pump['examples'][0]['lb'] and 'another form' in pump['not_as_typed'] and pump['total_matches'] == 0
    assert 'not_as_typed' not in run('examples', 'aide financière', '--language', 'fr')
    twice = run('examples', 'pompe à chaleur', 'pompe à chaleur', '--language', 'fr')['results']
    assert twice[0] == twice[1] and twice[0]['total_matches'] == 0
    for language, phrase in (('fr', 'mise en demeure'), ('fr', 'baux'), ('en', 'no fees'), ('en', 'C++'), ('en', '3-5 days'), ('en', 'is lost')):     # not «demeure la mise», «bal», «3.5»
        assert run('examples', phrase, '--language', language)['status'] == 'not_found'


def test_the_check_says_nothing_of_an_n_missing_before_a_number():
    # As the published check does; the instructions tell the assistant to look.
    assert run('check', 'den 5. Abrëll')['findings'][0]['suggestions'] == ['de']
    assert run('check', 'de 20. Dezember')['findings'] == []
    assert 'de 20. Dezember' in (SKILL / 'SKILL.md').read_text(encoding='utf-8')


def test_translated_passages():
    french = run('examples', 'en vertu de', 'ci-joint', '--language', 'fr', '--limit', '2')['results']
    assert set(french[0]['examples'][0]) == {'lb', 'fr', 'from'} and 'en vertu de' in french[0]['examples'][0]['fr'].casefold()
    assert french[1]['status'] == 'not_found'


def test_several_rules_as_text():
    done = subprocess.run([sys.executable, str(ENTRY), 'rule', '8.7.4', '6.2.1', '--text'], capture_output=True, text=True, encoding='utf-8').stdout
    assert done.startswith('8.7.4 D’Urieden (S. 71)\nDéi vertraulech Urieden') and '\n\n6.2.1 ' in done


def test_the_grammar_is_the_authors_text_with_its_licence():
    pages = sorted((PAGES / 'grammar').glob('0*.md'))
    skill = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
    assert len(pages) == 6 and '`verbs.md`' in skill and all(f'`{page.name}`' in skill for page in pages)
    for page in pages:
        text = page.read_text(encoding='utf-8')
        assert 'Caroline Döhmer' in text and 'CC BY-SA 4.0' in text and 'Adapted for LëtzTools' in text and not re.search('[\x00-\x08]', text)
    short = pages[0].read_text(encoding='utf-8')
    assert '| Sg. | 3. | Neutr. | *hatt / et / ‘t* | *hatt / et / ‘t* | *him / em* |' in short              # also those merged downwards
    assert '| Dat | *deem / dem / em* | *deem / dem / em* | *där / der* | *deenen / den* |' in short           # merged cells are filled
    assert 'datt ech iech et gesot hunn' in pages[3].read_text(encoding='utf-8').replace('**', '') and 'Datt een dat ka vergläichen' in pages[4].read_text(encoding='utf-8').replace('**', '')

    assert '| Sg. | 3. | Mask. | **hien** / *en*RED | **hien** / *en*KLIT | **him** / *em*KLIT |' in pages[2].read_text(encoding='utf-8')


def test_the_verbs_page_quotes_lod_and_lists_the_verbs_with_a_simple_past():
    page = (PAGES / 'grammar' / 'verbs.md').read_text(encoding='utf-8')
    quotes = re.findall('«([^»]+)»', page)[1:]                  # the first is the title of the chapter
    for result in run('examples', *quotes, '--limit', '1')['results']:
        assert result['total_matches'] >= 1, result['query']
    past = page[page.index('## Past'):page.index('- **No difference in meaning**')]
    listed = dict(re.findall(r'(\w+)(?: °or \w+)? \((\w+)\)', past))
    assert len(listed) == 26
    from letztools.data import records
    found = set()
    for record in records('lod-tables'):
        for infinitive in re.findall(r'"infinitive": "([^"]+)"(?:(?!"infinitive").)*?"pastSimple": \{"', json.dumps(record, ensure_ascii=False)):
            words = re.sub('d(ie|ue)rfen', 'däerfen', re.sub('dinn$', 'doen', infinitive)).split()
            found.update(words)
            assert any(word.endswith(verb) for word in words for verb in listed), infinitive
    for verb, form in listed.items():
        assert verb in found and form in json.dumps(run('forms', verb)['entries'], ensure_ascii=False), verb
    for rule in ('*géing* (from *goen*) is just as correct', '*hien hätt dat kéinte packen*', 'needs a dative object', 'Before *sech* it is optional'):
        assert rule in page


def test_phonetics_are_shown_where_the_instructions_say():
    words = ['Haus', 'Buch', 'Auto', 'goen', 'schéin', 'keen']
    assert run('lookup', 'Haus')['entries'][0]['ipa'] == 'hæːʊs' and 'ipa' in run('forms', 'goen')['entries'][0]
    assert all(result['entries'][0]['ipa'] for result in run('lookup', *words[:5])['results'])
    assert all(result['entries'][0]['ipa'] for result in run('lookup', *words, '--full')['results'])
    for short in (['lookup', 'Haus', '--brief'], ['forms', 'goen', '--brief']):
        assert 'ipa' not in run(*short)['entries'][0]
    assert not any('ipa' in result['entries'][0] for result in run('lookup', *words)['results'])


def test_state_names_and_letters():
    names = (PAGES / 'state-names.md').read_text(encoding='utf-8')
    assert '| Administration des contributions directes | Steierverwaltung |' in names and names.count('\n| ') > 165
    assert run('lookup', 'Kehlen', '--language', 'fr')['entries'][0]['lemma'] == 'Kielen'                      # the page sends localities to LOD
    letters = ' '.join((PAGES / 'letters.md').read_text(encoding='utf-8').split())
    guide = ' '.join(' '.join(path.read_text(encoding='utf-8').split()) for path in (PAGES / 'orthography').glob('*.md'))
    for quoted in ('Hutt Dir Iech mat Ären Noperen arrangéiert?', 'Maacht der iech fäerdeg!', 'Här Muller,', 'Bescht Gréiss', 'Jos Jeeminee', 'Moien alleguer',
                   'dënschdes, de véierten Abrëll'):
        assert quoted in letters and quoted in guide, quoted
    for phrase in ('mir hunn eis vun Ufank u geduuzt', 'mäi Mataarbechter huet mech bis viru Kuerzem nach gedierzt', 'verbleiwe mat beschte Gréiss',
                   'Merci am Viraus', 'Dir Dammen an Dir Hären'):
        assert phrase in letters and run('examples', phrase)['total_matches'] >= 1, phrase
    assert run('check', 'Moien Anne, Moie Marc, Gudde Moie Madamm Weber, Gudde Moien, Madamm Weber, Léiwe Marc,')['findings'] == []


def test_the_instructions_rank_the_sources_and_point_to_real_files():
    skill = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
    assert "the orthography guide, then LOD, then the spellchecker's word list as a backup" in skill and 'never decides a spelling' in skill
    for path in re.findall(r'`(references/[^`]+)`', skill):
        assert (SKILL / path).exists(), path
    assert sorted(path.name for path in PAGES.iterdir()) == ['grammar', 'letters.md', 'orthography', 'state-names.md']
