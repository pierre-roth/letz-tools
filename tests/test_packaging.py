"""Every host gets the same self-contained, offline skill."""
import ast
import json
import re
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'letz-tools'
ENTRY = SKILL / 'scripts' / 'letztools.py'
NETWORK_MODULES = {'socket', 'ssl', 'urllib', 'http', 'ftplib', 'smtplib', 'requests', 'httpx', 'aiohttp', 'subprocess', 'webbrowser'}


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def skill_files(skip=()):
    return [p for p in SKILL.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name != '.DS_Store'
            and not any(part.endswith('.egg-info') for part in p.parts) and p.relative_to(SKILL).parts[0] not in skip]


def test_versions_and_names_agree():
    version = next(line.split('"')[1] for line in (ROOT / 'pyproject.toml').read_text(encoding='utf-8').splitlines() if line.startswith('version = '))
    claude = load('.claude-plugin/plugin.json')
    entry, = load('.claude-plugin/marketplace.json')['plugins']
    agents_entry, = load('.agents/plugins/marketplace.json')['plugins']
    agy = load('.antigravity-plugin/plugin.json')
    root_manifest = load('plugin.json')
    codex = load('.codex-plugin/plugin.json')
    manifests = [claude, root_manifest, codex, agy]
    assert entry['source'] == './'
    assert agents_entry['name'] == 'letz-tools' and agents_entry['source'] == {'source': 'local', 'path': './'}
    assert {m['name'] for m in manifests} == {entry['name']} == {'letz-tools'}
    assert {m['version'] for m in manifests} | {entry['version']} == {version}
    assert root_manifest['license'] == 'MIT' and root_manifest['keywords'] and codex['keywords']
    assert agy['displayName'] == 'LëtzTools' and 1 <= len(agy['suggestedPrompts']) <= 3
    assert f"__version__ = '{version}'" in (SKILL / 'scripts' / 'letztools' / '__init__.py').read_text(encoding='utf-8')


def test_descriptions_do_not_promise_live_checks():
    for path in ['.claude-plugin/plugin.json', '.claude-plugin/marketplace.json', '.agents/plugins/marketplace.json',
                 '.antigravity-plugin/plugin.json', 'plugin.json', '.codex-plugin/plugin.json']:
        text = (ROOT / path).read_text(encoding='utf-8').lower()
        assert 'live' not in text and 'permission' not in text, path


def test_licence_is_declared_for_the_directory():
    assert (ROOT / 'LICENSE').read_text(encoding='utf-8').startswith('MIT License')
    assert load('.claude-plugin/plugin.json')['license'] == 'MIT'


def test_claude_icon_is_square_l_icon():
    icon = ROOT / load('.claude-plugin/plugin.json')['icon']
    assert icon == ROOT / '.claude-plugin' / 'icon.png'          # where Claude's directory reads the listing icon
    assert icon.read_bytes() == (ROOT / 'assets' / 'brand' / 'letztools-icon-on-light.png').read_bytes()
    width, height = struct.unpack('>II', icon.read_bytes()[16:24])
    assert width == height == 512


def test_referenced_icons_exist():
    interface = yaml.safe_load((SKILL / 'agents' / 'openai.yaml').read_text(encoding='utf-8'))['interface']
    assert (SKILL / interface['icon_small']).is_file() and (SKILL / interface['icon_large']).is_file()
    codex = load('.codex-plugin/plugin.json')['interface']
    for key in ['logo', 'logoDark', 'composerIcon', 'composerIconDark']:
        assert (ROOT / codex[key]).is_file()
    agy = load('.antigravity-plugin/plugin.json')
    assert (ROOT / agy['logo']).is_file()
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    for image in ['assets/brand/letztools-wordmark-on-dark.svg', 'assets/brand/letztools-wordmark-on-light.svg']:
        assert image in readme and (ROOT / image).is_file()


def test_skill_frontmatter_fits_every_host():
    head = yaml.safe_load((SKILL / 'SKILL.md').read_text(encoding='utf-8').split('---')[1])
    assert set(head) == {'name', 'description'}
    assert head['name'] == SKILL.name and len(head['name']) <= 64 and head['name'] == head['name'].lower()
    assert 50 < len(head['description']) <= 1024
    assert (SKILL / 'SKILL.md').read_text(encoding='utf-8').split('---', 2)[2].strip()


def test_no_symlinks_in_installed_files():
    for base in [SKILL, ROOT / '.claude-plugin', ROOT / '.antigravity-plugin', ROOT / '.agents', ROOT / 'assets']:
        assert not [p for p in base.rglob('*') if p.is_symlink()]


def test_skill_is_small_enough_for_every_host():
    files = skill_files()
    assert len(files) <= 100                                           # Gemini's file limit, with room
    assert sum(p.stat().st_size for p in files) <= 50 * 1024 * 1024    # hosted skill limits
    assert max(p.stat().st_size for p in files) <= 5 * 1024 * 1024     # Claude directory per-file limit
    assert not (SKILL / 'scripts' / 'vendor').exists()


def test_helpers_use_only_the_standard_library_and_no_network_modules():
    allowed = set(sys.stdlib_module_names) - NETWORK_MODULES if hasattr(sys, 'stdlib_module_names') else None
    for path in (SKILL / 'scripts').rglob('*.py'):
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
            for name in names:
                top = name.split('.')[0]
                assert top not in NETWORK_MODULES or name == 'urllib.parse', f'{path.name} imports {name}'   # quoting only
                assert top in {'letztools', 'urllib'} or allowed is None or top in allowed, f'{path.name} imports {name}'


def test_entrypoint_runs_without_site_packages():
    """The installed skill must not rely on a developer virtualenv."""
    help_text = subprocess.run([sys.executable, '-I', '-S', str(ENTRY), '--help'], check=True, capture_output=True, text=True).stdout
    for command in ['check', 'lookup', 'forms', 'examples', 'rules', 'rule']:
        assert command in help_text


def test_instructions_match_the_offline_design():
    text = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
    for command in ['check --file', 'lookup "', 'forms "', 'examples "', 'rules "', 'rule "', 'references/orthography/']:
        assert command in text
    assert 'scripts/letztools.py' in text and 'letz-tools/scripts' not in text     # Gemini's upload has no such folder
    for stale in ['vendor', 'Settings › Capabilities', 'May I send', 'downloads on first use', 'permission', 'same sources are online']:
        assert stale not in text
    assert len(text.split()) < 1600


def test_readme_links_only_what_a_release_or_the_repository_has():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert set(re.findall(r'releases/latest/download/([\w.-]+)', readme)) == {'letz-tools.zip'}
    assert all((ROOT / image).is_file() for image in re.findall(r'(?:src|srcset)="(assets/[^"]+)"', readme))
    # GitHub Copilot reads the marketplace file Claude uses and the manifest in the main folder.
    manifest = json.loads((ROOT / 'plugin.json').read_text(encoding='utf-8'))
    assert manifest['$schema'] == 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'
    assert set(manifest) <= {'$schema', 'name', 'version', 'description', 'author', 'homepage', 'repository', 'license', 'keywords', 'extensions'}


def test_packages_are_built_from_the_same_skill(tmp_path):
    built = tmp_path / 'dist'
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_packages.py'), '--out', str(built)], check=True, capture_output=True)
    assert sorted(p.name for p in built.iterdir()) == sorted(['letz-tools-chatgpt.zip', 'letz-tools-claude-plugin.zip',
                                                              'letz-tools-claude.zip', 'letz-tools.zip'])
    expected = {p.relative_to(SKILL).as_posix(): p.read_bytes() for p in skill_files()}
    layouts = {'letz-tools-chatgpt.zip': 'skills/letz-tools/', 'letz-tools-claude-plugin.zip': 'skills/letz-tools/',
               'letz-tools-claude.zip': 'letz-tools/', 'letz-tools.zip': ''}
    for name, prefix in layouts.items():
        with zipfile.ZipFile(built / name) as archive:
            names = archive.namelist()
            assert not [n for n in names if '__pycache__' in n or n.endswith(('.pyc', '.DS_Store')) or 'egg-info' in n]
            inside = {n[len(prefix):]: archive.read(n) for n in names if n.startswith(prefix)}
            if name == 'letz-tools.zip':
                head = yaml.safe_load(archive.read('SKILL.md').decode('utf-8').split('---')[1])
                assert name == head['name'] + '.zip'             # Gemini refuses any other file name
                wanted = {k: v for k, v in expected.items() if k.split('/')[0] not in {'agents', 'assets'}}
                assert inside == wanted and 'SKILL.md' in names and len(names) <= 100
                assert {Path(n).suffix for n in names} <= {'.md', '.txt', '.json', '.py'}
                # Microsoft 365 Copilot takes 10 MB zipped and 50 MB unpacked, with at most 1,024 characters of description.
                assert (built / name).stat().st_size <= 10_000_000 and sum(i.file_size for i in archive.infolist()) <= 50_000_000
                assert len(head['description']) <= 1024
            else:
                assert {k: v for k, v in inside.items() if k in expected} == expected
            if name == 'letz-tools-chatgpt.zip':
                assert {'plugin.json', '.codex-plugin/plugin.json', 'assets/icon.png', 'assets/icon-dark.png', 'LICENSE'} <= set(names)
                assert not [n for n in names if n.startswith('assets/brand/')]
            if name == 'letz-tools-claude-plugin.zip':
                assert {'.claude-plugin/plugin.json', '.claude-plugin/icon.png', 'README.md', 'LICENSE'} <= set(names)
                readme = archive.read('README.md').decode('utf-8')
                assert all(image in names for image in re.findall(r'(?:src|srcset)="(assets/[^"]+)"', readme))
                assert '.claude-plugin/marketplace.json' not in names
            extracted = tmp_path / name
            archive.extractall(extracted)
        entry = extracted / prefix / 'scripts' / 'letztools.py'
        done = subprocess.run([sys.executable, '-I', '-S', str(entry), 'check', '--text', 'Ech hunn den Buhc.'], capture_output=True, text=True, encoding='utf-8')
        assert [f['text'] for f in json.loads(done.stdout)['findings']] == ['den', 'Buhc'], name
