"""Minimal .xlsx and .docx text readers (standard library)."""
import re, zipfile
from xml.etree import ElementTree as ET
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}

def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1

def sheets(path):
    with zipfile.ZipFile(path) as z:
        shared = []
        if 'xl/sharedStrings.xml' in z.namelist():
            for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si', NS):
                shared.append(''.join(t.text or '' for t in si.iter('{%s}t' % NS['m'])))
        names = sorted(n for n in z.namelist() if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', n))
        for name in names:
            rows = []
            for row in ET.fromstring(z.read(name)).iter('{%s}row' % NS['m']):
                cells = {}
                for c in row.findall('m:c', NS):
                    v = c.find('m:v', NS); t = c.get('t')
                    if t == 'inlineStr':
                        text = ''.join(x.text or '' for x in c.iter('{%s}t' % NS['m']))
                    elif v is None: text = ''
                    elif t == 's': text = shared[int(v.text)]
                    else: text = v.text or ''
                    cells[_col(c.get('r'))] = text.strip()
                rows.append([cells.get(i, '') for i in range(max(cells) + 1)] if cells else [])
            yield name, rows

def docx_tables(path):
    """The top-level tables of a .docx as rows of cell texts; a table nested in a cell is read as that cell's text."""
    W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read('word/document.xml'))
    body = root.find(W + 'body')
    out = []
    for tbl in body.findall(W + 'tbl'):
        rows = []
        for tr in tbl.findall(W + 'tr'):
            rows.append([' '.join(filter(None, (''.join(t.text or '' for t in p.iter(W + 't')).strip() for p in tc.iter(W + 'p'))))
                         for tc in tr.findall(W + 'tc')])
        out.append(rows)
    paras = [''.join(t.text or '' for t in p.iter(W + 't')) for p in body.findall(W + 'p')]
    return out, paras
