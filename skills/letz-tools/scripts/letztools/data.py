"""Locate and read the language data that comes with the skill. No network access."""
from __future__ import annotations

import bisect
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / 'data'


class DataError(RuntimeError):
    """A data file is missing or unreadable: an installation fault, not a language verdict."""


def read(path: Path) -> str:
    try:
        return path.read_text(encoding='utf-8')
    except (OSError, ValueError) as error:
        raise DataError(f'The data file {path.name} is missing or unreadable. Reinstall LëtzTools.') from error


def sources(key=None, folder=None):
    """Provenance of the bundled data: dataset, licence and publication date."""
    try:
        summary = json.loads(read((folder or DATA) / 'SOURCES.json'))
        if not isinstance(summary, dict) or not isinstance(summary.get('sources'), dict):
            raise ValueError('unexpected summary')
    except ValueError as error:
        raise DataError('The data summary is unreadable. Reinstall LëtzTools.') from error
    if key is None:
        return summary
    info = summary['sources'].get(key)
    if not isinstance(info, dict):
        raise DataError(f'The {key} data is not listed. Reinstall LëtzTools.')
    keep = ('title', 'publisher', 'licence', 'dataset', 'resource', 'resource_published', 'version',
            'landing_url', 'pdf_url', 'extracted_on')
    return {**{k: info[k] for k in keep if k in info}, 'bundled_on': summary.get('built_on')}


def bundled_files(key: str, folder=None) -> list:
    """The data files of one source, as listed in SOURCES.json."""
    folder = folder or DATA
    info = sources(folder=folder)['sources'].get(key)
    names = info.get('bundled_files') if isinstance(info, dict) else None
    if not names:
        raise DataError(f'The {key} data is not listed. Reinstall LëtzTools.')
    return [folder / str(name) for name in names]


def _matching_lines(text, needles):
    """The lines of `text` that contain one of the case-folded needles, in order.

    Each needle is searched through the whole text at once, which is far quicker
    than testing every line for every needle when a call asks about many words.
    """
    lines = text.split('\n')
    if needles is None:
        return lines
    folded = text.casefold()
    starts, position = [], 0
    for line in folded.split('\n'):                   # case folding can change a line's length, never the number of lines
        starts.append(position)
        position += len(line) + 1
    hits = set()
    for needle in dict.fromkeys(needles):
        if not needle:
            continue
        position = folded.find(needle)
        while position >= 0:
            index = bisect.bisect_right(starts, position) - 1
            hits.add(index)
            position = folded.find(needle, starts[index + 1]) if index + 1 < len(starts) else -1
    return [lines[index] for index in sorted(hits)]


def records(key: str, needles=None, folder=None):
    """Yield the JSON records of one source, one record per line.

    With `needles` (case-folded strings), only lines containing one of them are
    parsed, so a lookup reads the files without decoding every entry.
    """
    for path in bundled_files(key, folder):
        for line in _matching_lines(read(path), needles):
            if len(line) < 2:
                continue
            try:
                record = json.loads(line[:-1] if line.endswith(',') else line)
            except ValueError as error:
                raise DataError(f'The data file {path.name} is unreadable. Reinstall LëtzTools.') from error
            if not isinstance(record, dict) or 'id' not in record:
                raise DataError(f'The data file {path.name} is unreadable. Reinstall LëtzTools.')
            yield record
