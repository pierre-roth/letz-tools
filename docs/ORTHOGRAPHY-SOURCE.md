# Official orthography source

The source is the official ZLS/SCRIPT book,
[D'Lëtzebuerger Orthografie](https://zls.gouvernement.lu/lb/orthographe.html).
The [publication record](https://zls.gouvernement.lu/lb/actualites/publications/letzebuerger-orthografie.html)
was updated on 2 July 2026 and describes the sixth edition, publication year 2026,
ISBN 978-99959-1-163-8. The linked [PDF](https://zls.gouvernement.lu/dam-assets/pdfen/web-letzortho-oplo6-v01.pdf)
has an imprint stating sixth printing, Luxembourg 2024, copyright MENJE 2019.
Both dates are reported rather than inventing a new edition date.

The PDF has 120 physical pages, including covers, versus 116 pages described by
the publication record. Physical PDF pages 12–96 contain the ten orthography
chapters, numbered printed pages 10–94. The bundle holds all 183 numbered
chapters, sections and subsections, including four-part identifiers. It excludes
the preface, phonetics appendix and historical essay. A PDF link's `#page=49`
means physical PDF page 49, which is printed page 47. Results provide both.

## Extraction

`tools/build_data.py` downloads the PDF, verifies it (995,307 bytes, SHA-256
`be3f14e8bdffa971b34873b51b7e7184fffe9f0e01c7e81aac4e448e5404a550`) and only then
applies its edition-specific page and font profile with pypdf 7.1.0, a
build-time dependency that is no longer shipped. It uses the publisher's
typography to tell headings from examples, joins headings split across lines,
and keeps the original wording, examples, remarks, exceptions and in-text
cross-references. PDF bullet-font characters are represented as `›`; other
emphasis and table layout are not reconstructed. Source line breaks and line-end
hyphens remain, so the page link should be consulted for typography or an exact
visual quotation. The result is `data/orthography.json`, which the `rules`,
`rule` and `contents` commands search, and the same text as one Markdown file
per chapter in `references/orthography/`, which the assistant reads whole.

A changed PDF fails the build instead of silently producing a different text.
When the publisher issues a new edition, recheck the landing page, imprint, page
offsets and headings before updating the build.

[Orthotrainer](https://orthotrainer.lu/) is another ZLS-endorsed reference. Its
chapter numbers differ from the book (trainer chapter 8 is the book's chapter
6), so it is not substituted for the numbered book.

## Verification

Checks cover all 183 numbered headings, their order, unique identifiers, wrapped
headings, cross-references and the final subsection 10.5.2. Rules 6.1.1 and
6.2.1 were checked against the PDF, including printed and physical page numbers,
the continuation of 6.1.1 onto the next page, and the optional-n examples.
Automated tests of the search logic use invented short examples; separate tests
check the structure of the bundled file and that the chapter files hold the
same text.
