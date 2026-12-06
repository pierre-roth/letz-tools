"""Guide search on invented sections: the fixtures are not quotations from the official book."""
import json

from letztools.orthography import OrthographyGuide

PDF = 'https://zls.gouvernement.lu/dam-assets/pdfen/web-letzortho-oplo6-v01.pdf'


def sample(section='6.1.1', text='Invented example: Alpha; exception: Beta.', heading='Synthetic heading'):
    return {'section': section, 'heading': heading, 'text': text, 'pdf_page': 49, 'printed_page': 47,
            'pdf_page_end': 50, 'printed_page_end': 48, 'source_url': PDF + '#page=49', 'cross_references': ['2.3.3']}


def guide(tmp_path, sections=None):
    sections = sections or [sample('6', '', 'Synthetic chapter'), sample('6.1', '', 'Synthetic parent'), sample(),
                            sample('6.2.1', 'Invented text: Gamma is optional.', 'Synthetic optional form'),
                            sample('8.1', 'Invented wrapped ex-\nample about Bindestréch.', 'Synthetic hyphen')]
    path = tmp_path / 'orthography.json'
    path.write_text(json.dumps({'source': {'title': 'Synthetic guide', 'pdf_url': PDF}, 'sections': sections}, ensure_ascii=False), encoding='utf-8')
    return OrthographyGuide(path)


def test_parent_preserves_children_examples_exceptions_and_crossrefs(tmp_path):
    result = guide(tmp_path).rule('6.1')
    assert result['status'] == 'ok' and result['subsections'] == ['6.1.1']
    assert 'exception: Beta.' in result['text'] and 'Gamma' not in result['text']
    assert result['cross_references'] == ['2.3.3'] and result['printed_page_end'] == 48
    assert result['source_url'].endswith('#page=49') and result['source']['title'] == 'Synthetic guide'


def test_rule_accepts_common_ways_of_writing_a_section(tmp_path):
    for written in ['6.1.1', ' 6.1.1 ', '§6.1.1', '6.1.1.']:
        assert guide(tmp_path).rule(written)['section'] == '6.1.1'
    assert guide(tmp_path).rule('6.9')['status'] == 'not_found'
    for invalid in ['', 'n-Reegel', '11.1', '6..1']:
        assert guide(tmp_path).rule(invalid)['status'] == 'invalid_request'


def test_search_ranks_headings_and_returns_excerpts_not_whole_sections(tmp_path):
    result = guide(tmp_path).search('optional Gamma')
    assert result['status'] == 'ok' and result['hits'][0]['section'] == '6.2.1'
    assert 'text' not in result['hits'][0] and 'Gamma' in result['hits'][0]['excerpt']
    assert result['warnings']                                    # extraction caveat is always stated
    assert guide(tmp_path).search('ex-ample Bindestréch')['hits'][0]['section'] == '8.1'
    assert guide(tmp_path).search('example')['hits'][0]['section'] in {'6.1.1', '8.1'}    # joined across the line break
    assert guide(tmp_path).search('Zeppelin')['status'] == 'no_matches'
    assert guide(tmp_path).search(' ')['status'] == 'invalid_request'
    assert guide(tmp_path).search('Gamma', limit='many')['status'] == 'invalid_request'
    assert len(guide(tmp_path).search('Invented', limit=99)['hits']) <= 5


def test_missing_or_damaged_guide_is_unavailable_not_a_rule(tmp_path):
    missing = OrthographyGuide(tmp_path / 'absent.json')
    assert missing.rule('6.1.1')['status'] == 'unavailable' and missing.search('n-Reegel')['status'] == 'unavailable'
    (tmp_path / 'orthography.json').write_text('{"sections": [{"heading": "no number"}]}', encoding='utf-8')
    damaged = OrthographyGuide(tmp_path / 'orthography.json').rule('6.1.1')
    assert damaged['status'] == 'unavailable' and 'Reinstall' in damaged['warnings'][0] and 'text' not in damaged


def test_section_numbers_and_parts_of_compounds_are_found(tmp_path):
    book = guide(tmp_path, [sample('6', '', 'Synthetic chapter'), sample('6.1', 'Invented parent text.', 'Synthetic parent'),
                            sample('8', 'Invented text.', 'Grouss- a Klengschreiwung'), sample('8.1', 'Invented Groussbuschtaf.', 'Synthetic capitals')])
    assert book.search('6.1')['hits'][0]['section'] == '6.1' and book.search('§ 6.1')['hits'][0]['section'] == '6.1'
    assert book.search('Groussschreiwung')['hits'][0]['section'] == '8'       # heading says «Grouss- a Klengschreiwung»


def test_contents_lists_headings_with_pages(tmp_path):
    whole = guide(tmp_path).contents()
    assert whole['status'] == 'ok' and whole['sections'][:2] == ['6 Synthetic chapter (p. 47)', '6.1 Synthetic parent (p. 47)']
    part = guide(tmp_path).contents('6.1')
    assert [line.split()[0] for line in part['sections']] == ['6.1', '6.1.1']
    assert guide(tmp_path).contents('9')['status'] == 'not_found'
    assert guide(tmp_path).contents('abc')['status'] == 'invalid_request'
    assert OrthographyGuide(tmp_path / 'absent.json').contents()['status'] == 'unavailable'


def test_excerpt_offsets_stay_accurate_after_sharp_s(tmp_path):
    prefix = 'Straße ' * 40
    book = guide(tmp_path, [sample('4.3.4.2', prefix + 'Targetword follows here.', 'Synthetic sharp s')])
    hit = book.search('Targetword')['hits'][0]
    assert 'Targetword follows here.' in hit['excerpt']
