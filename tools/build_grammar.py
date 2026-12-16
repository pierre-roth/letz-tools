#!/usr/bin/env python3
"""Turn chapters of Caroline Döhmer's «Aspekte der luxemburgischen Syntax» into the skill's grammar pages.

    python tools/build_grammar.py fetch      # the publisher's web edition into build/sources/grammar/
    python tools/build_grammar.py compile    # writes skills/letz-tools/references/grammar/

The book (Melusina Press, CC BY-SA 4.0) is a study of how Luxembourgish is
written and spoken, with a short grammar. The pages keep the author's wording,
examples and tables. Left out, and said so at the top of every page: the
sections that compare other languages, discuss method or test statistics, the
footnotes, the references in brackets and the figures.
"""
import argparse
import re
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'build' / 'sources' / 'grammar'
TARGET = ROOT / 'skills' / 'letz-tools' / 'references' / 'grammar'
BOOK = 'https://www.melusinapress.lu/projects/aspekte-der-luxemburgischen-syntax'
READ = 'https://www.melusinapress.lu/read/aspekte-der-luxemburgischen-syntax-e8b87753-2842-43c6-997b-c2723c277e66/section/'
PAGES = [       # file, title, section of the web edition, the numbered parts that are kept
    ('04-wortarten-und-formen.md', '4 Kleine Wortarten- und Flexionslehre', '5b6022be-4408-4a96-b2de-3d73f95dd9b3', ['4.']),
    ('05-possession-und-partitiv.md', '5 Genitiv, Possession und Partitiv', '5a0b07e5-2758-4dd7-934a-b79c0d347404',
     ['5.1.4', '5.2.2', '5.2.3', '5.3.2', 'Partitivpronomen', '5.3.5']),
    ('06-personalpronomen.md', '6 Starke und schwache Personalpronomen', 'fde7de8f-fc13-4df3-8268-8afbcb104c38', ['6.2.2', '6.4', '6.5', '6.6', '6.8']),
    ('07-pronomenfolge.md', '7 Pronomencluster', 'e4f43e50-ca99-443c-baca-ad1d57a442a4', ['7.2', '7.4']),
    ('08-verbstellung-im-nebensatz.md', '8 Verbcluster', '5cfed209-8f40-43f8-ac44-ff43be78417c',
     ['8.2.1', '8.2.2', '8.2.3', '8.2.4', '8.3.1', '8.3.2', '8.6']),
    ('09-nebensatzeinleitung.md', '9 Syntax der Nebensatzeinleitungen', '71a02274-adf5-4929-a479-c13a79e5e188',
     ['9.1.2', '9.3']),
]
HEAD = """# {title}

Aus: Caroline Döhmer, *Aspekte der luxemburgischen Syntax*, Melusina Press, 2019, DOI 10.26298/QJZ4-3Q96. {book} · Lizenz [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.de); this page is under the same licence.
Adapted for LëtzTools: the author's wording, examples and tables; without footnotes, bracketed references, figures and most of the discussion of method and of other languages. Kept here: {kept}.
Examples with a source in brackets are quoted from chats, news and letters in their original spelling, some with mistakes; the others are the author's. The book describes usage: where it gives percentages, the rarer order exists too. For spelling, the orthography guide decides. Some references lead to a figure, a section or an example that is not kept here.
"""
VOID = {'br', 'img', 'hr', 'input', 'meta', 'link', 'path', 'wbr'}


class Book(HTMLParser):
    """The text blocks of one section of the web edition as (kind, text): head, p, li, example, table."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.stack, self.text, self.kind = [], [], [], None
        self.table, self.row, self.cell = None, None, None

    def _has(self, *classes):
        return any(name in classes for _, names in self.stack for name in names)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        names = (attrs.get('class') or '').split()
        if tag not in VOID:
            self.stack.append((tag, names))
        if tag == 'br':
            self._raw('\n' if self.kind == 'example' or self.cell else ' ')
        elif tag == 'u' and self._in_example():
            self._raw('\x03')
        elif tag in ('em', 'i') and not self._in_example():
            self._raw('\x01')
        elif tag in ('h2', 'h3', 'h4', 'h5'):
            self._open('head' + tag[1])
        elif tag == 'li':
            self._open('li')
        elif tag == 'p' and self.table is None:
            if self.kind != 'li':
                self._open('example' if 'example' in names else 'p')
        elif tag == 'table':
            self._close()
            self.table, self.caption = [], []
        elif tag == 'tr' and self.table is not None:
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = ([], int(attrs.get('colspan') or 1), 'Melusina_Table_Header' in names, 'Melusina_Table_Vertically_Merged' in names)

    def handle_endtag(self, tag):
        if tag == 'u' and self._in_example():
            self._raw('\x04')
        if tag in ('em', 'i') and not self._in_example():
            self._raw('\x02')
        if tag in ('h2', 'h3', 'h4', 'h5', 'li') or (tag == 'p' and self.table is None and self.kind != 'li'):
            self._close()
        elif tag in ('td', 'th') and self.cell:
            text = ' / '.join(filter(None, _tidy(''.join(self.cell[0])).replace('|', '/').split('\n')))
            if not text and self.cell[3] and self.table and len(self.row) < len(self.table[-1]):
                text = self.table[-1][len(self.row)][0]        # a cell merged with the one above it
            self.row += [(text, self.cell[2])] * self.cell[1]         # a merged cell holds for every column it spans
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == 'table':
            if ''.join(self.caption).strip():
                self.blocks.append(('caption', ''.join(self.caption)))
            self.blocks.append(('table', self.table))
            self.table = None
        while self.stack:
            if self.stack.pop()[0] == tag:
                break

    def _in_example(self):
        return any(tag == 'p' and 'example' in names for tag, names in self.stack)

    def _open(self, kind):
        self._close()
        self.kind = kind

    def _close(self):
        text = ''.join(self.text)
        if self.kind and text.strip(' \x01\x02\n'):
            self.blocks.append((self.kind, text))
        self.text, self.kind = [], None

    def _raw(self, text):
        if self.cell:
            self.cell[0].append(text)
        elif self.kind:
            self.text.append(text)

    def handle_data(self, data):
        if any(tag == 'caption' for tag, _ in self.stack):
            if not any(tag in ('sup', 'cite') for tag, _ in self.stack):
                self.caption.append(re.sub(r'\s+', ' ', data))
            return
        if self._has('numberParagraph') or any(tag in ('sup', 'cite') for tag, _ in self.stack):
            if self.stack and any(tag == 'cite' for tag, _ in self.stack):
                self._raw('\x00')                       # where a reference stood
            return
        if self._has('grammaticAnnotation'):            # the small capitals under a glossed word
            data = f'[{data.strip()}]' if data.strip() else data
        self._raw(data if data == '\n' else re.sub(r'\s+', ' ', data))


def _tidy(text):
    def reference(match):                               # «(vgl. Bruch 1955: 45f.)» goes, «(so auch im Deutschen, vgl. …)» keeps its remark
        rest = re.sub(r'\b(vgl\.?( auch)?|u\.a\.|siehe|nach|hierzu|dazu|auch)(?=\W|$)', '', match.group(1).replace('\x00', '')).strip(' ,;:&.')
        return '' if len(rest) < 12 or re.search(r'(angelehnt|Darstellung|Tabelle)', rest) else f' ({rest})'
    text = re.sub(r'\s*\(([^()]*\x00[^()]*)\)', reference, text).replace('\x00', '')
    text = re.sub(r'\x03(\s*)([^\x03\x04]*?)(\s*)\x04', lambda m: m[1] + (f'**{m[2]}**' if m[2] else '') + m[3], text)      # underlined in the book
    text = re.sub(r'\x02(\s*)\x01', r'\1', text)                              # italics that end and start again
    text = re.sub(r'\x01(\s*)([^\x01\x02]*?)(\s*)\x02', lambda m: m[1] + ('*' + re.sub(r'^\*', r'\\*', m[2]) + '*' if m[2] else '') + m[3], text)
    text = re.sub(r'[\x01-\x04]', '', text)
    text = re.sub(r'\(\s*\)', '', text)
    text = re.sub(r'(?<=Eigenschaften) von\s*(?=\))', '', text)               # the name behind it was a reference
    text = re.sub(r',(?=\*\w)', ', ', text)
    text = re.sub(r'^(\(\d+\))(?=\S)', r'\1 ', text)
    return '\n'.join(re.sub(r' +([.,;:)])', r'\1', re.sub(r'[ \t]+', ' ', line)).strip() for line in text.split('\n')).strip()


def _table(rows):
    rows = [[(re.sub(r'/ (/ )+', '/ ', text), is_head) for text, is_head in row] for row in rows if any(text for text, _ in row)]
    if [text for text, _ in rows[0]] == ['Num.', 'Pers.', 'Genus', 'Nominativ', 'Akkusativ', 'Akkusativ', 'Dativ']:
        rows = [row[:4] + row[5:] for row in rows]                        # table 68: the spans of the web edition overlap here,
        rows = [[(re.sub(r'^\*([^ */]+) / ', r'**\1** / *', text), is_head) for text, is_head in row] for row in rows]      # and its bold full forms are lost
    rows = [[row[0]] + [('', is_head) for _, is_head in row[1:]] if len(row) > 2 and len({text for text, _ in row}) == 1 else row for row in rows]     # a title across the table
    if not rows[0][0][0] and all(text for text, _ in rows[0][1:]):
        rows[0] = [(text, True) for text, _ in rows[0]]                   # column titles the web edition does not mark as such
    width = max(len(row) for row in rows)
    grid = [[text for text, _ in row] + [''] * (width - len(row)) for row in rows]
    head = grid.pop(0) if sum(is_head for _, is_head in rows[0]) >= len(rows[0]) / 2 else [''] * width
    line = lambda cells: '| ' + ' | '.join(cells) + ' |'
    return '\n'.join([line(head), line(['---'] * width), *map(line, grid)])


def page(title, html, kept):
    start = html.index('class="teidiv')
    book = Book()
    end = min(i for i in (html.find('class="notes"', start), html.find('<script', start)) if i > 0)      # before the footnotes
    book.feed(html[html.rindex('<', 0, start):html.rindex('<', 0, end)])
    out, keep = [], False
    for kind, content in book.blocks:
        if kind.startswith('head'):
            heading = _tidy(content)
            number = re.match(r'(\d+(?:\.\d+)*)\.? ', heading)
            if number:
                part = number.group(1)
                keep = any(part == name.rstrip('.') or part.startswith(name.rstrip('.') + '.') for name in kept)
            elif number is None and '5.3.2' in kept:        # chapter 5.3.3 is divided by words, not numbers
                keep = heading in kept
            if keep:
                out.append('#' * (int(kind[4]) if kind[4:].isdigit() else 2) + ' ' + heading.strip('*'))
        elif keep and kind == 'caption':
            out.append('**' + _tidy(content).replace('*', '') + '**')
        elif keep and kind == 'table':
            out.append(_table(content))
        elif keep and kind == 'li':
            out.append('- ' + _tidy(content).replace('\n', ' '))
        elif keep and kind == 'example':
            out.append('\n'.join('> ' + line + '  ' for line in _tidy(content).split('\n') if line).rstrip())
        elif keep:
            text = _tidy(content)
            if text:
                out.append(text.replace('\n', ' '))
    body = '\n\n'.join(out)
    body = re.sub(r'(?m)^(- .*)\n\n(?=- )', r'\1\n', body)
    return HEAD.format(title=title, book=BOOK, kept=', '.join(part.rstrip('.') for part in kept)) + '\n' + body + '\n'


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, _, section, _ in PAGES:
        request = urllib.request.Request(READ + section, headers={'User-Agent': 'Mozilla/5.0 (offline reference build)'})
        with urllib.request.urlopen(request, timeout=60) as response:
            (CACHE / name.replace('.md', '.html')).write_bytes(response.read())
        time.sleep(1)


def compile_pages():
    TARGET.mkdir(parents=True, exist_ok=True)
    for name, title, _, kept in PAGES:
        text = page(title, (CACHE / name.replace('.md', '.html')).read_text(encoding='utf-8'), kept)
        (TARGET / name).write_text(text, encoding='utf-8')
        print(name, len(text.encode()), 'bytes', text.count('\n| ---'), 'tables', text.count('\n> ('), 'examples')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('step', choices=['fetch', 'compile'])
    fetch() if parser.parse_args().step == 'fetch' else compile_pages()
