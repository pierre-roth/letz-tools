"""Helpers for building small invented data folders in the bundled format."""
import json


def write_bundle(folder, files_by_source, **stats):
    """Write `{source: {file name: text}}` and the SOURCES.json that lists them."""
    summary = {'built_on': '2026-01-01', 'sources': {}}
    for key, files in files_by_source.items():
        for name, text in files.items():
            (folder / name).write_bytes(text.encode('utf-8'))
        summary['sources'][key] = {'title': 'test data', 'licence': 'test', 'resource_published': '2025-12-31',
                                   'bundled_files': list(files), **stats.get(key, {})}
    (folder / 'SOURCES.json').write_text(json.dumps(summary), encoding='utf-8')
    return folder


def json_lines(rows):
    return '[\n' + ',\n'.join(json.dumps(row, ensure_ascii=False, separators=(',', ':')) for row in rows) + '\n]\n'
