#!/usr/bin/env python3
"""Build the translated passages and the page of official state names from the open datasets.

    python tools/build_extras.py fetch      # into build/sources/
    python tools/build_extras.py compile    # data/parallel-*.txt and references/state-names.md

Run after tools/build_data.py. The text is the publishers', joined and never reworded.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import io
import json
import re
import sys
import urllib.parse
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _office import docx_tables, sheets             # noqa: E402
from build_data import DATA, SKILL, SOURCES, get, sha256, write_shards       # noqa: E402

PORTAL = 'https://data.public.lu/api/1/datasets/{slug}/'
DATASETS = {       # key: (data.public.lu slug, how to pick the resource)
    'translations': ('meisproochegen-iwwersetzungskorpus-fir-dletzebuergescht', lambda r: 'lu-fr-de-en' in r['url'].lower()),
    'translations-metadata': ('meisproochegen-iwwersetzungskorpus-fir-dletzebuergescht', lambda r: 'metadaten' in r['url'].lower()),
    'ministries': ('liste-ministres-et-ministeres-fr-de-en-lb-2023', lambda r: r['url'].endswith('.xlsx')),
    'administrations': ('liste-dadministrations-et-dorganismes-de-letat-luxembourgeois-en-francais-allemand-anglais-et-ou-luxembourgeois', lambda r: r['url'].endswith('.xlsx')),
    'titles': ('liste-des-fonctions-aupres-de-letat-luxembourgeois-et-leur-traduction-en-allemand-anglais-et-luxembourgeois', lambda r: r['url'].endswith('.docx')),
}
NAMES_HEAD = """# Official names of state bodies and titles

From the open lists of the Service information et presse du gouvernement (CC0, data.public.lu; {dates}). LOD has almost none of these names; it does have the localities: `lookup "Kehlen" --language fr` gives «Kielen». A body that is not listed here has no Luxembourgish name of its own in the state's list: keep its French name. The spelling is the list's. It translates names and does not show whether a body still exists: some have since been merged or renamed, as marked where known.
"""
SUCCEEDED = {       # still in the list, but gone; checked on gouvernement.lu and transports.public.lu
    "Office luxembourgeois de l'accueil et de l'intégration": "until 2019; reception of asylum seekers is now with the Office national de l'accueil (ONA)",
    'Verkéiersverbond (Communauté des transports)': 'until 2021; now part of the Administration des transports publics',
}


def fetch():
    manifest = {}
    for key, (slug, pick) in DATASETS.items():
        meta = json.loads(get(PORTAL.format(slug=slug)))
        resource = max((r for r in meta['resources'] if pick(r)), key=lambda r: r.get('last_modified') or r.get('created_at') or '')
        data, target = get(resource['url']), SOURCES / key
        target.mkdir(parents=True, exist_ok=True)
        name = Path(urllib.parse.urlparse(resource['url']).path).name
        if name.endswith('.zip'):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for member in archive.infolist():
                    if not member.is_dir() and not Path(member.filename).name.startswith('.'):
                        (target / Path(member.filename).name).write_bytes(archive.read(member))
        else:
            (target / name).write_bytes(data)
        manifest[key] = {'title': meta['title'], 'publisher': (meta.get('organization') or {}).get('name'), 'licence': meta.get('license'),
                         'dataset': f'https://data.public.lu/datasets/{slug}/', 'resource': resource['title'], 'resource_url': resource['url'],
                         'sha256': sha256(data), 'resource_published': (resource.get('last_modified') or resource.get('created_at') or '')[:10]}
        print(key, resource['title'])
    manifest['fetched_on'] = datetime.date.today().isoformat()
    (SOURCES / 'extras-manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def compile_parallel():
    """The ZLS translation corpus: Luxembourgish originals with their professional French, German and English translations."""
    meta = {}
    for _, rows in sheets(SOURCES / 'translations-metadata' / 'LU-FR-DE-EN_Metadaten.xlsx'):
        head = rows[0]
        column = {name: head.index(name) for name in ('#', 'Datum', 'Aart vu Contenu', 'Quell')}
        for row in rows[1:]:
            row = row + [''] * (len(head) - len(row))
            meta[int(row[column['#']])] = {'source': row[column['Quell']], 'kind': row[column['Aart vu Contenu']], 'date': row[column['Datum']]}
        break
    lines, stats = [], collections.Counter()
    flat = lambda text: re.sub(r'\s+', ' ', text).strip()         # one segment per line, tabs between the columns
    with open(SOURCES / 'translations' / 'LU-FR-DE-EN.jsonl', encoding='utf-8') as source:
        for line in source:
            row = json.loads(line)
            info = meta[row['id']]
            stats[info['source']] += 1
            stats['words'] += len(row['lb'].split())
            lines.append('\t'.join([str(row['id']), info['source'], info['kind'], info['date'], *(flat(row[key]) for key in ('lb', 'fr', 'de', 'en'))]))
    return write_shards('parallel', lines, wrap=False), {'segments': len(lines), 'lb_words': stats.pop('words'), 'by_source': dict(stats.most_common()),
                                                           'columns': ['id', 'source', 'kind', 'date', *('lb', 'fr', 'de', 'en')]}


def _only(folder, suffix):
    return next(path for path in sorted((SOURCES / folder).iterdir()) if path.suffix == suffix)


def compile_names(manifest):
    """references/state-names.md: the bodies and titles for which the state publishes a Luxembourgish name."""
    flat = lambda cell: re.sub(r'\s+', ' ', (cell or '').replace('\xa0', ' ')).strip().replace('|', '/')
    groups = {'Ministries': [], 'Administrations and public bodies': [], 'Titles in the civil service': []}
    for number, (_, sheet) in enumerate(sheets(_only('ministries', '.xlsx'))):
        if number:                                      # the first sheet lists the members of the government by name
            groups['Ministries'] += [(row + [''] * 4)[:4] for row in sheet]
    groups['Ministries'] = [[fr, de, en, lb] for fr, en, de, lb in groups['Ministries']]
    _, sheet = next(iter(sheets(_only('administrations', '.xlsx'))))
    groups['Administrations and public bodies'] = [(row + [''] * 4)[:4] for row in sheet[1:]]
    for table in docx_tables(_only('titles', '.docx'))[0]:
        groups['Titles in the civil service'] += [row for row in table if len(row) == 4 and row[0] != 'Français']
    dates = ', '.join(f"{key} {manifest[key]['resource_published']}" for key in ('ministries', 'administrations', 'titles'))
    out, count = [NAMES_HEAD.format(dates=dates)], 0
    for title, rows in groups.items():
        rows = [list(map(flat, row)) for row in rows]
        rows = [row for row in rows if row[0] and row[3] not in ('', '-', '/') and len(set(row)) > 1]         # one name in all four needs no table
        rows = sorted({row[0].casefold(): row for row in rows}.values(), key=lambda row: row[0].casefold())
        count += len(rows)
        out += [f'## {title}', '', '| Français | Lëtzebuergesch | Deutsch | English |', '| --- | --- | --- | --- |',
                *(f'| {fr}{f" [{SUCCEEDED[fr]}]" if fr in SUCCEEDED else ""} | {lb} | {de} | {en} |' for fr, de, en, lb in rows), '']
    (SKILL / 'references' / 'state-names.md').write_text('\n'.join(out), encoding='utf-8')
    print('state-names.md', count, 'names')


def compile_all():
    manifest = json.loads((SOURCES / 'extras-manifest.json').read_text(encoding='utf-8'))
    summary = json.loads((DATA / 'SOURCES.json').read_text(encoding='utf-8'))
    files, stats = compile_parallel()
    summary['sources']['translations'] = {
        **manifest['translations'], 'bundled_files': files, 'bundled_bytes': sum((DATA / name).stat().st_size for name in files), **stats}
    (DATA / 'SOURCES.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    compile_names(manifest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('step', choices=['fetch', 'compile'])
    fetch() if parser.parse_args().step == 'fetch' else compile_all()
