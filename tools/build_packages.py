#!/usr/bin/env python3
"""Build the ChatGPT, Claude, Gemini and Microsoft 365 Copilot packages from one source tree.

    dist/letz-tools-chatgpt.zip         ChatGPT / Codex plugin
    dist/letz-tools-claude-plugin.zip   Claude plugin (Customize > Plugins > upload)
    dist/letz-tools-claude.zip          Claude skill (Customize > Skills > upload)
    dist/letz-tools.zip                 Gemini app (Customize > Skills > Create > Upload) and
                                        Microsoft 365 Copilot (Plugins > Add > Upload)

Only letz-tools.zip belongs in a GitHub release: the README links to it. ChatGPT,
Claude, Antigravity and GitHub Copilot install straight from the repository's main
branch, so a build must not add anything the repository lacks: every package is a
copy of tracked files.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'letz-tools'
# Gemini rejects an upload that contains a file type it does not support. The size limits are those of
# Microsoft 365 Copilot Cowork, the narrower ones (Gemini takes 100 files and 100 MB): learn.microsoft.com,
# «Customize Copilot Cowork», 25 November 2026.
UPLOAD_TYPES = {'.md', '.txt', '.json', '.py'}
UPLOAD_MAX_FILES, UPLOAD_MAX_UNPACKED, UPLOAD_MAX_ZIP = 100, 50_000_000, 10_000_000
GEMINI_SKIP = {'agents', 'assets'}          # ChatGPT interface metadata and its icons
README_IMAGES = ('assets/brand/letztools-wordmark-on-dark.svg', 'assets/brand/letztools-wordmark-on-light.svg')


def allowed(path):
    return not any(part in {'__pycache__', '.DS_Store'} or part.endswith('.egg-info') for part in path.parts) and path.suffix not in {'.pyc', '.pyo'}


def copy_tree(source, destination, skip=()):
    for path in source.rglob('*'):
        relative = path.relative_to(source)
        if path.is_file() and allowed(relative) and relative.parts[0] not in skip:
            if path.is_symlink():
                raise ValueError(f'Unexpected symlink: {path}')
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)


def archive(source, target):
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for path in sorted(source.rglob('*')):
            if path.is_file():
                name = path.relative_to(source).as_posix()
                info = zipfile.ZipInfo(name, date_time=(2026, 12, 6, 0, 0, 0))
                info.external_attr = 0o644 << 16
                out.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    print(f'{target} ({target.stat().st_size:,} bytes)')


def check_data():
    """Refuse to package a skill whose bundled references are incomplete."""
    data = SKILL / 'data'
    try:
        summary = json.loads((data / 'SOURCES.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise SystemExit('Bundled data is missing; run tools/build_data.py.') from None
    listed = {name for source in summary['sources'].values() for name in source['bundled_files']} | {'SOURCES.json'}
    present = {path.name for path in data.iterdir() if path.is_file() and allowed(Path(path.name))}
    if listed != present:
        raise SystemExit(f'Bundled data does not match SOURCES.json: {sorted(listed ^ present)}')
    if summary['sources']['spellchecker'].get('without_metadata'):
        raise SystemExit('The word list lacks n-rule metadata; run tools/harvest_spelling.py.')


def check_upload(folder):
    files = [path for path in folder.rglob('*') if path.is_file()]
    wrong = sorted(path.relative_to(folder).as_posix() for path in files if path.suffix not in UPLOAD_TYPES)
    if wrong:
        raise SystemExit(f'File types Gemini may reject: {wrong}')
    if len(files) > UPLOAD_MAX_FILES or sum(path.stat().st_size for path in files) > UPLOAD_MAX_UNPACKED:
        raise SystemExit('The upload exceeds 100 files or 50 MB unpacked.')
    if not (folder / 'SKILL.md').is_file():
        raise SystemExit('SKILL.md must be in the main folder of the upload.')


def main():
    options = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    options.add_argument('--out', type=Path, default=ROOT / 'dist', help='folder for the four archives (default: dist)')
    out = options.parse_args().out.resolve()
    check_data()
    stage = Path(tempfile.mkdtemp(prefix='letztools-packages-'))      # owned by this run, removed at the end

    plugin = stage / 'chatgpt'
    copy_tree(SKILL, plugin / 'skills' / SKILL.name)
    manifest = json.loads((ROOT / 'plugin.json').read_text(encoding='utf-8'))
    (plugin / 'plugin.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    copy_tree(ROOT / '.codex-plugin', plugin / '.codex-plugin')
    copy_tree(ROOT / 'assets', plugin / 'assets', skip={'brand'})
    shutil.copyfile(ROOT / 'LICENSE', plugin / 'LICENSE')

    # Claude plugin for Customize > Plugins > upload (same layout as the marketplace install).
    claude_plugin = stage / 'claude-plugin'
    copy_tree(SKILL, claude_plugin / 'skills' / SKILL.name)
    shutil.copytree(ROOT / '.claude-plugin', claude_plugin / '.claude-plugin', ignore=shutil.ignore_patterns('marketplace.json', '.DS_Store'))
    shutil.copyfile(ROOT / 'README.md', claude_plugin / 'README.md')
    shutil.copyfile(ROOT / 'LICENSE', claude_plugin / 'LICENSE')
    for image in README_IMAGES:                     # the README's header must not point at missing files
        (claude_plugin / image).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / image, claude_plugin / image)

    # Single skill for Claude's Customize > Skills upload: one folder named after the skill.
    claude = stage / 'claude'
    copy_tree(SKILL, claude / SKILL.name)

    # Gemini and Microsoft 365 Copilot: SKILL.md in the main folder, supported file types only.
    gemini = stage / 'gemini' / SKILL.name
    copy_tree(SKILL, gemini, skip=GEMINI_SKIP)
    check_upload(gemini)

    out.mkdir(parents=True, exist_ok=True)
    archive(plugin, out / 'letz-tools-chatgpt.zip')
    archive(claude_plugin, out / 'letz-tools-claude-plugin.zip')
    archive(claude, out / 'letz-tools-claude.zip')
    # Gemini reads the skill's folder name from the ZIP's file name and requires it to equal the name in SKILL.md.
    archive(gemini, out / f'{SKILL.name}.zip')
    if (out / f'{SKILL.name}.zip').stat().st_size > UPLOAD_MAX_ZIP:
        raise SystemExit('letz-tools.zip exceeds the 10 MB Microsoft 365 Copilot takes.')
    shutil.rmtree(stage)


if __name__ == '__main__':
    main()
