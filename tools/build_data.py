#!/usr/bin/env python3
"""Compile the offline language data bundled in the skill (maintainer action).

Everything the skill consults at run time is produced here from official
sources, so that installed copies never send a user's text anywhere:

- the word list behind spellchecker.lu and its affix file (CC0, data.public.lu)
- the spelling service's own per-word n-rule metadata (tools/harvest_spelling.py)
- the LOD dictionary and its inflection tables (CC0, data.public.lu)
- D'Lëtzebuerger Orthografie, the official guide, as JSON and as one Markdown file per chapter

    python tools/build_data.py fetch      # download the current sources
    python tools/harvest_spelling.py      # collect the n-rule metadata
    python tools/build_data.py compile    # write skills/.../data and references/orthography

`compile` needs the tested pypdf==7.1.0 for the guide (dev dependency only).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'luxembourgish-writing'
DATA = SKILL / 'data'
SOURCES = ROOT / 'build' / 'sources'
sys.path.insert(0, str(SKILL / 'scripts'))

from letztools import spelling  # noqa: E402  (shared flag encoder and general rule)

PORTAL = 'https://data.public.lu/api/1/datasets/{slug}/'
DATASETS = {
    'spellchecker': 'spellchecker-dwuertlescht-hanner-spellchecker-lu',
    'lod': 'letzebuerger-online-dictionnaire-lod-linguistesch-daten',
    'lod-tables': 'letzebuerger-online-dictionnaire-lod-flexiounstabellen',
}
GUIDE = {
    'title': 'D’Lëtzebuerger Orthografie',
    'publisher': 'SCRIPT / ZLS',
    'authors': 'CPLL / ZLS',
    'version': '6. Oplo; PDF imprint: Lëtzebuerg 2024; publication page: 2026',
    'landing_url': 'https://zls.gouvernement.lu/lb/orthographe.html',
    'publication_url': 'https://zls.gouvernement.lu/lb/actualites/publications/letzebuerger-orthografie.html',
    'pdf_url': 'https://zls.gouvernement.lu/dam-assets/pdfen/web-letzortho-oplo6-v01.pdf',
    'sha256': 'be3f14e8bdffa971b34873b51b7e7184fffe9f0e01c7e81aac4e448e5404a550',
}
HEADERS = {'User-Agent': 'LetzTools/0.2 (offline data build; github.com/pierre-roth/letz-tools)'}
SHARD_BYTES = 4_000_000     # every bundled file stays well under 5 MiB
PYPDF_VERSION = '7.1.0'


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=180) as reply:
        return reply.read()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- fetch

def fetch():
    SOURCES.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for key, slug in DATASETS.items():
        meta = json.loads(get(PORTAL.format(slug=slug)))
        archives = [r for r in meta['resources'] if r.get('format') == 'zip']
        resource = max(archives, key=lambda r: r.get('last_modified') or r.get('created_at') or '')
        data = get(resource['url'])
        target = SOURCES / key
        if target.exists():
            shutil.rmtree(target)
        target.mkdir()
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for member in archive.infolist():
                name = Path(member.filename).name
                if member.is_dir() or not name or name.startswith('.'):
                    continue
                (target / name).write_bytes(archive.read(member))
        manifest[key] = {'title': meta['title'], 'publisher': (meta.get('organization') or {}).get('name'),
                         'licence': meta.get('license'), 'dataset': f'https://data.public.lu/datasets/{slug}/',
                         'resource': resource['title'], 'resource_url': resource['url'],
                         'resource_published': (resource.get('last_modified') or resource.get('created_at') or '')[:10],
                         'sha256': sha256(data), 'files': sorted(p.name for p in target.iterdir())}
        print(f"{key}: {resource['title']} ({len(data):,} bytes)")
    pdf = get(GUIDE['pdf_url'])
    if sha256(pdf) != GUIDE['sha256']:
        raise SystemExit('The publisher PDF has changed. Review the extraction profile before bundling it.')
    (SOURCES / 'guide').mkdir(exist_ok=True)
    (SOURCES / 'guide' / 'orthografie.pdf').write_bytes(pdf)
    manifest['guide'] = dict(GUIDE)
    manifest['fetched_on'] = datetime.date.today().isoformat()
    (SOURCES / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('guide: verified PDF')


# ---------------------------------------------------------------- shared writers

def write_shards(prefix, lines, *, wrap):
    """Write text lines into numbered files; `wrap` makes each file a JSON array."""
    for old in DATA.glob(prefix + '-*'):
        old.unlink()
    shards, current, size = [], [], 0
    for line in lines:
        encoded = len(line.encode('utf-8')) + 2
        if current and size + encoded > SHARD_BYTES:
            shards.append(current); current, size = [], 0
        current.append(line); size += encoded
    if current:
        shards.append(current)
    names = []
    for number, shard in enumerate(shards, 1):
        name = f"{prefix}-{number}.{'json' if wrap else 'txt'}"
        body = '[\n' + ',\n'.join(shard) + '\n]\n' if wrap else '\n'.join(shard) + '\n'
        (DATA / name).write_text(body, encoding='utf-8')
        names.append(name)
    return names


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


# ---------------------------------------------------------------- spelling

def compile_spelling(allow_partial):
    folder = SOURCES / 'spellchecker'
    words = [w for w in (folder / 'lb_LU_unmunched.dic').read_text(encoding='utf-8').split('\n')[1:] if w]
    harvested = {}
    path = SOURCES / 'spelling-metadata.tsv'
    if path.exists():
        for line in path.read_text(encoding='utf-8').split('\n'):
            if line:
                word, correct, applicable, reversible, previous, variant = line.split('\t')
                harvested[word] = (correct == '1', applicable == '1', reversible == '1', previous == '1', variant)
    missing = [w for w in words if w not in harvested]
    if missing and not allow_partial:
        raise SystemExit(f'{len(missing)} forms have no n-rule metadata yet; run tools/harvest_spelling.py.')
    # «Hien» for «hien»: the service's answer for the capitalised form, where it is not a list form itself.
    listed, capitals, unasked = set(words), {}, 0
    for word in words:
        capital = word[0].upper() + word[1:]
        if not (word[0].islower() and word[1:] == word[1:].lower() and len(word) > 1) or capital in listed:
            continue
        if word in harvested and capital in harvested:
            capitals[word] = spelling.capital_flags(harvested[word], capital, harvested[capital])
        else:
            unasked += 1
    if unasked and not allow_partial:
        raise SystemExit(f'{unasked} capitalised forms have no metadata yet; run tools/harvest_spelling.py.')
    lines, stats = [], {'forms': len(words), 'n_rule_applicable': 0, 'n_rule_reversible': 0, 'rejected_by_service': 0,
                        'previous_word_exceptions': 0, 'capitalised_without_n_rule': 0, 'capitalised_own_answer': 0,
                        'without_metadata': len(missing) + unasked}
    for word in words:
        row = harvested.get(word)
        flags = spelling.encode_flags(word, row).split('\t') if row else ['?']
        if row:
            stats['n_rule_applicable'] += row[1]; stats['n_rule_reversible'] += row[2]
            stats['rejected_by_service'] += not row[0]
            stats['previous_word_exceptions'] += row[3] != spelling.requests_drop_by_rule(word)
            extra = capitals.get(word, [])
            stats['capitalised_without_n_rule'] += 'c' in extra
            stats['capitalised_own_answer'] += any(flag[:1] == 'C' for flag in extra)
            flags += extra
        lines.append('\t'.join([word, *filter(None, flags)]))
    names = write_shards('words', lines, wrap=False)
    # Replacement and similar-letter tables guide suggestions; they come from the same affix file.
    rep, similar, try_order = [], [], ''
    for line in (folder / 'lb_LU.aff').read_text(encoding='utf-8').split('\n'):
        parts = line.split()
        if len(parts) == 3 and parts[0] == 'REP' and not parts[1].isdigit():
            rep.append([parts[1], parts[2].replace('_', ' ')])
        elif len(parts) == 2 and parts[0] == 'MAP' and not parts[1].isdigit():
            similar.append(re.findall(r'\(([^)]+)\)|(.)', parts[1]))
        elif len(parts) == 2 and parts[0] == 'TRY':
            try_order = parts[1]
    similar = [[a or b for a, b in group] for group in similar]
    (DATA / 'suggest.json').write_text(json.dumps({'replacements': rep, 'similar': similar, 'try': try_order},
                                                  ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return names + ['suggest.json'], stats


# ---------------------------------------------------------------- dictionary

NO_SPACE_BEFORE = re.compile(r'^[.,;:!?)\]…»“”%]+$')
NO_SPACE_BEFORE_PREFIX = re.compile(r'^[.,;:!?)\]…»“”%]+')
NO_SPACE_AFTER = ("'", '’', '(', '[', '„', '«')


def sentence(element):
    """Join LOD's word tokens the way the site prints them."""
    text, register = '', []
    for child in element:
        if child.tag == 'attribute':
            if child.text:
                register.append(child.text.strip())
            continue
        token = (child.text or '').strip()
        if not token:
            continue
        glued = (child.get('partOfPreviousWord') or child.get('partOfPreviousInflectedHeadword')
                 or NO_SPACE_BEFORE.match(token) or text.endswith(NO_SPACE_AFTER))
        text += token if not text or glued else ' ' + token
    return text, register


def texts(element, tag):
    return [c.text.strip() for c in element.findall(tag) if c.text and c.text.strip()]


def plural_forms(element):
    forms = []
    for inflection in element.findall('inflection'):
        for form in inflection.findall('form'):
            if form.text:
                item = {'form': form.text.strip()}
                if form.get('nRuleForm'):
                    item['n_rule_form'] = form.get('nRuleForm')
                if form.get('rare'):
                    item['rare'] = True
                forms.append(item)
        for note in texts(inflection, 'declensionInfo'):
            forms.append({'note': note})
    return forms


def links(element):
    found = []
    for link in element.findall('internalLink'):
        item = {'id': link.get('idRef'), 'lemma': (link.text or '').strip()}
        for key in ('relation', 'pos'):
            if link.get(key):
                item[key] = link.get(key)
        found.append(item)
    return found


def put(target, key, value):
    if value:
        target[key] = value


def convert_meaning(element):
    meaning = {'id': element.get('id')}
    put(meaning, 'number', (element.findtext('number') or '').strip())
    put(meaning, 'expression', texts(element, 'secondaryHeadword'))
    put(meaning, 'register', texts(element, 'attribute'))
    put(meaning, 'domain', texts(element, 'domain'))
    put(meaning, 'grammar', texts(element, 'grammaticalInformation'))
    put(meaning, 'declension', texts(element, 'declensionInfo'))
    put(meaning, 'plural', plural_forms(element))
    put(meaning, 'see', links(element))
    translations = {}
    for target in element.findall('targetLanguage'):
        parts = []
        for child in target:
            if not (child.text and child.text.strip()):
                continue
            # One-letter kinds keep 240,000 translation parts compact: term, clarifier, function, definition.
            kind = {'translation': 't', 'semanticClarifier': 'c', 'function': 'f', 'definition': 'd'}.get(child.tag, child.tag)
            part = [kind, child.text.strip()]
            if child.get('partOfSpeech'):
                part.append(child.get('partOfSpeech'))
            parts.append(part)
        put(translations, target.get('lang'), parts)
    put(meaning, 'translations', translations)
    examples = []
    for example in element.findall('examples/example'):
        text, register = sentence(example.find('text')) if example.find('text') is not None else ('', [])
        item = {'text': text}
        put(item, 'register', register)
        gloss = example.find('gloss')
        if gloss is not None:
            put(item, 'gloss', sentence(gloss)[0])
        if text:
            examples.append(item)
    put(meaning, 'examples', examples)
    synonyms = [s for group in element.findall('synonyms') for s in texts(group, 'synonym')]
    put(meaning, 'synonyms', synonyms)
    return meaning


def convert_infobox(element):
    box = {'label': element.get('label')}
    lists = []
    for group in element.findall('infoboxList'):
        items = []
        for item in group.findall('infoboxListItem'):
            entry = {}
            put(entry, 'type', item.get('type'))
            put(entry, 'links', links(item))
            put(entry, 'text', texts(item, 'infoboxTextItem'))
            items.append(entry)
        lists.append({'type': group.get('type'), 'items': items})
    put(box, 'lists', lists)
    notes = []
    for note in element.findall('infoboxText'):
        item = {}
        put(item, 'type', note.get('type'))
        put(item, 'text', (note.text or '').strip())
        notes.append(item)
    put(box, 'notes', notes)
    free = []
    for block in element.findall('freeFormText'):
        text = ''
        for child in block:
            piece = ' '.join(''.join(child.itertext()).split())
            if not piece:
                continue
            glued = bool(NO_SPACE_BEFORE_PREFIX.match(piece)) or text.endswith(NO_SPACE_AFTER)
            text += piece if not text or glued else ' ' + piece
        if not text:
            text = ' '.join(''.join(block.itertext()).split())
        item = {'lang': block.get('lang'), 'text': text}
        put(item, 'links', links(block))
        free.append(item)
    put(box, 'text', free)
    put(box, 'external', texts(element, 'externalLink'))
    return box


def convert_entry(element):
    lemma = element.find('lemma')
    entry = {'id': element.get('id'), 'lemma': lemma.text.strip()}
    put(entry, 'n_rule_form', lemma.get('nRuleForm'))
    put(entry, 'trademark', bool(lemma.get('trademark')))
    put(entry, 'ipa', (element.findtext('ipa') or '').strip())
    structures = []
    for micro in element.findall('microStructure'):
        pos = micro.find('partOfSpeech')
        structure = {'pos': pos.text.strip() if pos is not None and pos.text else None}
        if pos is not None:
            put(structure, 'gender', pos.get('gen'))
            put(structure, 'pos_type', pos.get('type'))
        put(structure, 'auxiliary', texts(micro, 'auxiliaryVerb'))
        put(structure, 'past_participle', texts(micro, 'pastParticiple'))
        put(structure, 'plural', plural_forms(micro))
        put(structure, 'declension', texts(micro, 'declensionInfo'))
        put(structure, 'scientific_name', texts(micro, 'scientificName'))
        put(structure, 'register', texts(micro, 'attribute'))
        put(structure, 'see', links(micro))
        put(structure, 'synonyms', [s for group in micro.findall('synonyms') for s in texts(group, 'synonym')])
        units = []
        for unit in micro.findall('grammaticalUnit'):
            item = {}
            put(item, 'grammar', texts(unit, 'grammaticalInformation'))
            item['meanings'] = [convert_meaning(m) for m in unit.findall('meaning')]
            units.append(item)
        structure['units'] = units
        structures.append(structure)
    entry['structures'] = structures
    put(entry, 'infoboxes', [convert_infobox(b) for b in element.findall('infobox')])
    groups = []
    for group in element.findall('allSynonyms/synonymGroup'):
        item = {'terms': [t for part in group.findall('fromTerms') for t in texts(part, 'term')],
                'synonyms': [s for part in group.findall('toSynonyms') for s in texts(part, 'syn')]}
        put(item, 'number', (group.findtext('number') or '').strip())
        put(item, 'register', texts(group, 'attribute'))
        groups.append(item)
    put(entry, 'synonym_groups', groups)
    other = []
    for item in element.findall('allSynonyms/otherPotentialSynonyms/toSynonym'):
        for term in texts(item, 'syn'):
            synonym = {'term': term}
            put(synonym, 'register', texts(item, 'attribute'))
            other.append(synonym)
    put(entry, 'other_synonyms', other)
    put(entry, 'categories', [c for part in element.findall('categories') for c in texts(part, 'category')])
    return entry


def compile_dictionary():
    lines, count, meanings, examples = [], 0, 0, 0
    for _, element in ET.iterparse(SOURCES / 'lod' / 'new_lod-art.xml'):
        if element.tag != 'entry':
            continue
        entry = convert_entry(element)
        count += 1
        for structure in entry['structures']:
            for unit in structure['units']:
                meanings += len(unit['meanings'])
                examples += sum(len(m.get('examples', [])) for m in unit['meanings'])
        lines.append(dumps(entry))
        element.clear()
    return write_shards('lod', lines, wrap=True), {'entries': count, 'meanings': meanings, 'examples': examples}


def table(element):
    children = list(element)
    if not children:
        return (element.text or '').strip()
    result = {}
    for child in children:
        if child.tag in result:
            raise ValueError(f'Duplicate <{child.tag}> inside <{element.tag}>')
        result[child.tag] = table(child)
    return result


def verb_tables(element):
    """Split verbs with two auxiliaries (hunn/sinn) into one table per paradigm."""
    shared, groups = {}, []
    for child in element:
        if child.tag == 'auxiliaryVerb':
            groups.append([child])
        elif groups:
            groups[-1].append(child)
        else:
            if child.tag in shared:
                raise ValueError(f'Duplicate <{child.tag}> before <auxiliaryVerb> in {element.get("id")}')
            shared[child.tag] = table(child)
    if not groups:
        return [table(element)]
    tables = []
    for group in groups:
        paradigm = dict(shared)
        for child in group:
            if child.tag in paradigm:
                raise ValueError(f'Duplicate <{child.tag}> in verb paradigm {element.get("id")}')
            paradigm[child.tag] = table(child)
        tables.append(paradigm)
    return tables


def compile_tables():
    lines, kinds = [], {'verbConjugation': 0, 'adjDeclension': 0}
    for _, element in ET.iterparse(SOURCES / 'lod-tables' / 'new_lod-tab.xml'):
        if element.tag not in kinds:
            continue
        base = {'id': element.get('id'), 'kind': 'verb' if element.tag == 'verbConjugation' else 'adjective'}
        for key, value in element.attrib.items():
            if key != 'id':
                base[key] = value
        tables = verb_tables(element) if element.tag == 'verbConjugation' else [table(element)]
        for parsed in tables:
            kinds[element.tag] += 1
            lines.append(dumps({**base, 'table': parsed}))
        element.clear()
    return write_shards('forms', lines, wrap=True), {'verb_tables': kinds['verbConjugation'], 'adjective_tables': kinds['adjDeclension']}


# ---------------------------------------------------------------- orthography guide

HEADING = re.compile(r'^(?P<id>(?:10|[1-9])(?:\.\s*\d+){1,4}|(?:10|[1-9])\.)(?:\s+)(?P<title>\S.*)$')


def _space(text):
    return re.sub(r'\s+', ' ', text).strip()


def extract_guide(data):
    """Verified sixth-edition profile: physical pages 12–96, printed 10–94."""
    import importlib.metadata
    from pypdf import PdfReader
    if importlib.metadata.version('pypdf') != PYPDF_VERSION:
        raise SystemExit(f'Extract the guide with the tested pypdf=={PYPDF_VERSION}.')
    if sha256(data) != GUIDE['sha256']:
        raise SystemExit('The publisher PDF has changed. Review the extraction profile before bundling it.')
    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) != 120:
        raise SystemExit('Unexpected page count in the guide.')
    sections, current = [], None
    for physical in range(12, 97):
        page = reader.pages[physical - 1]
        heading_lines, last_y = [], None

        # Font membership identifies wrapped headings, rather than guessing from prose.
        def visitor(text, cm, tm, font, size):
            nonlocal last_y
            if not text.strip():
                return
            if any(face in str((font or {}).get('/BaseFont', '')) for face in ('GothamNarrow-Bold', 'TradeGothicLTPro-BdCn20')):
                y = round(tm[5], 1)
                if y == last_y and heading_lines:
                    heading_lines[-1] += text
                else:
                    heading_lines.append(text)
                last_y = y
            else:
                last_y = None
        raw = page.extract_text(visitor_text=visitor) or ''
        bold = {_space(line) for line in heading_lines}
        lines = raw.replace('\xad', '').splitlines()
        # Running chapter number and page header occupy the first two lines.
        if len(lines) < 2 or not re.match(r'^\s*\d+', lines[1]):
            raise SystemExit(f'Unrecognized running header on page {physical}.')
        lines = lines[2:]
        index = 0
        while index < len(lines):
            line = re.sub(r'^\s*V\s+', '› ', lines[index])
            match = HEADING.match(line.strip())
            if match and _space(line) in bold:
                section_id = re.sub(r'\s+', '', match['id']).rstrip('.')
                title = match['title'].strip()
                while (index + 1 < len(lines) and _space(lines[index + 1]) in bold
                       and not HEADING.match(lines[index + 1].strip())):
                    index += 1
                    title += ' ' + lines[index].strip()
                current = {'section': section_id, 'heading': title, 'text': '',
                           'pdf_page': physical, 'printed_page': physical - 2,
                           'pdf_page_end': physical, 'printed_page_end': physical - 2,
                           'source_url': f"{GUIDE['pdf_url']}#page={physical}"}
                sections.append(current)
            elif current is not None:
                current['text'] += line.rstrip() + '\n'
                if line.strip():
                    current['pdf_page_end'] = physical
                    current['printed_page_end'] = physical - 2
            index += 1
    for section in sections:
        section['text'] = section['text'].strip()
        groups = re.findall(r'\bcf\.\s*([\d.,;\s]+)', section['text'])
        section['cross_references'] = sorted({ref for group in groups for ref in re.findall(r'\d+(?:\.\d+)+', group)})
    ids = [s['section'] for s in sections]
    if len(ids) != 183 or len(set(ids)) != len(ids) or not all(i in ids for i in ['1.1', '6.1.1', '6.2.1', '7.2', '10.5.2']):
        raise SystemExit('Guide section validation failed.')
    if ids != sorted(ids, key=lambda value: tuple(map(int, value.split('.')))):
        raise SystemExit('Guide section order failed.')
    return sections


CHAPTER_FILES = {1: 'vokaler-a-i-o-u', 2: 'vokal-e', 3: 'diphthongen', 4: 'konsonanten', 5: 'verben', 6: 'n-reegel',
                 7: 'friemwierder', 8: 'grouss-a-klengschreiwung', 9: 'getrennt-an-zesummeschreiwung',
                 10: 'interpunktioun'}


def write_chapters(sections):
    """One Markdown file per chapter, so that a whole chapter can be read as the book has it."""
    folder = SKILL / 'references' / 'orthography'
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for number, slug in CHAPTER_FILES.items():
        chapter = [s for s in sections if s['section'].split('.')[0] == str(number)]
        first, last = chapter[0]['printed_page'], max(s['printed_page_end'] for s in chapter)
        parts = [f"# {number} {chapter[0]['heading']}\n\n{GUIDE['title']}, {GUIDE['version'].split(';')[0]}, "
                 f"S. {first}–{last}. PDF: {chapter[0]['source_url']}\n\n{chapter[0]['text']}".rstrip()]
        for section in chapter[1:]:
            level = '#' * min(section['section'].count('.') + 1, 4)
            parts.append(f"{level} {section['section']} {section['heading']} (S. {section['printed_page']})\n\n{section['text']}".rstrip())
        (folder / f'{number:02d}-{slug}.md').write_text('\n\n'.join(parts) + '\n', encoding='utf-8')


def compile_guide():
    sections = extract_guide((SOURCES / 'guide' / 'orthografie.pdf').read_bytes())
    source = {**GUIDE, 'extracted_on': datetime.date.today().isoformat()}
    (DATA / 'orthography.json').write_text(json.dumps({'source': source, 'sections': sections}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    write_chapters(sections)
    return ['orthography.json'], {'sections': len(sections)}


# ---------------------------------------------------------------- compile

def compile_all(allow_partial):
    manifest = json.loads((SOURCES / 'manifest.json').read_text(encoding='utf-8'))
    DATA.mkdir(exist_ok=True)
    summary = {'built_on': datetime.date.today().isoformat(), 'sources_fetched_on': manifest.get('fetched_on'), 'sources': {}}
    for key, builder in [('spellchecker', lambda: compile_spelling(allow_partial)), ('lod', compile_dictionary),
                         ('lod-tables', compile_tables), ('guide', compile_guide)]:
        files, stats = builder()
        info = {k: v for k, v in manifest[key].items() if k != 'files' and (key, k) != ('guide', 'licence')}
        summary['sources'][key] = {**info, 'bundled_files': files,
                                   'bundled_bytes': sum((DATA / name).stat().st_size for name in files), **stats}
        print(key, stats, files)
    summary['sources']['spellchecker']['n_rule_metadata'] = (
        'Per-word validity and n-rule metadata as answered by the public LOD API '
        '(https://lod.lu/api/doc, POST /api/lb/spellchecker/check-words) for every form of the word list '
        'and for the capitalised form of every lower-case one. Details: docs/SPELLCHECKER-SOURCE.md in the '
        'project repository.')
    (DATA / 'SOURCES.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    total = sum(p.stat().st_size for p in DATA.iterdir())
    print(f'{len(list(DATA.iterdir()))} files, {total / 1e6:.1f} MB in {DATA.relative_to(ROOT)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('step', choices=['fetch', 'compile'])
    parser.add_argument('--allow-partial', action='store_true', help='compile even if n-rule metadata is incomplete (development only)')
    args = parser.parse_args()
    fetch() if args.step == 'fetch' else compile_all(args.allow_partial)


if __name__ == '__main__':
    main()
