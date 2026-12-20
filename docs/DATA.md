# Bundled data

LëtzTools reads official references that are packaged with the skill in
`skills/letz-tools/data/` and, for the orthography guide, also in
`skills/letz-tools/references/orthography/`. `SOURCES.json` in the
data folder records, for each data file, the dataset page, the exact resource, its
publication date and what was produced from it. The pages under `references/`
name their source at the top.

| Bundled files | Source |
| --- | --- |
| `words-*.txt`, `suggest.json` | [Spellchecker: d'Wuertlëscht hanner spellchecker.lu](https://data.public.lu/datasets/spellchecker-dwuertlescht-hanner-spellchecker-lu/) (CC0) and the n-rule answers of the [public LOD API](https://lod.lu/api/doc) for every form |
| `lod-*.json` | [LOD – Linguistesch Daten](https://data.public.lu/datasets/letzebuerger-online-dictionnaire-lod-linguistesch-daten/) (CC0) |
| `forms-*.json` | [LOD – Flexiounstabellen](https://data.public.lu/datasets/letzebuerger-online-dictionnaire-lod-flexiounstabellen/) (CC0) |
| `orthography.json`, `references/orthography/*.md` | [D'Lëtzebuerger Orthografie](https://zls.gouvernement.lu/lb/orthographe.html), 6th edition, the official guide as published on the ZLS site |

All four are published by the Zenter fir d'Lëtzebuerger Sprooch (the guide
together with SCRIPT). Details: [spelling](SPELLCHECKER-SOURCE.md),
[orthography guide](ORTHOGRAPHY-SOURCE.md).

Beside these references of the standard:

| Bundled files | Source |
| --- | --- |
| `references/grammar/0*.md` | Caroline Döhmer, [Aspekte der luxemburgischen Syntax](https://www.melusinapress.lu/projects/aspekte-der-luxemburgischen-syntax), Melusina Press 2019, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), from the publisher's web edition |
| `parallel-*.txt` | [Méisproochegen Iwwersetzungskorpus fir d'Lëtzebuergescht](https://data.public.lu/datasets/meisproochegen-iwwersetzungskorpus-fir-dletzebuergescht/) (CC0), ZLS: 10,807 passages with professional French, German and English translations |
| `references/state-names.md` | the lists of [ministries](https://data.public.lu/datasets/liste-ministres-et-ministeres-fr-de-en-lb-2023/), [administrations](https://data.public.lu/datasets/liste-dadministrations-et-dorganismes-de-letat-luxembourgeois-en-francais-allemand-anglais-et-ou-luxembourgeois/) and [titles](https://data.public.lu/datasets/liste-des-fonctions-aupres-de-letat-luxembourgeois-et-leur-traduction-en-allemand-anglais-et-luxembourgeois/) of the Service information et presse (CC0), the rows that have a Luxembourgish name |
| `references/grammar/verbs.md` | written for LëtzTools: a summary, with many of its examples, of Caroline Döhmer, «D'Grondstrukture vun de Lëtzebuerger Verben», in *D'Lëtzebuerger Verben*, ZLS and SCRIPT 2020, p. 10–26 ([author's preprint](https://doehmer.net/wp-content/uploads/2022/09/verbebuch-intro-cd-2020-preprint.pdf)); additions are marked ° |
| `references/letters.md` | written for LëtzTools; every quotation names its source |

The translated passages preserve the source wording, including occasional
mistakes. Use them to compare usage and phrasing. Check spelling against the
orthography guide and forms against LOD before adopting a passage's wording.

The numbered grammar pages keep the author's wording, examples and tables. They leave out
the footnotes, the references in brackets, the figures, and the sections on
method, statistics and other languages; each page names the sections it keeps.
The study describes how Luxembourgish is used and quotes it as written, so it is
the reference for grammar and never for spelling.

A source is included when it is official or scholarly, answers something the
three references of the standard do not, and is used by the models in tests.
Left out on that measure: transcribed speech, word counts, the search index of
lod.lu, the guide to easy language, and lists of formulas from course sites.

Data files are split so that none exceeds 4 MB, use only `.txt` and `.json`, and
the dictionary files hold one entry per line so a lookup scans them without
loading everything. Nothing in them is generated or inferred: dictionary entries,
senses, examples and inflection tables are the publisher's, the word list
carries the official service's own answers, and the guide is the book's text,
once as JSON for searching and once as one Markdown file per chapter for
reading.

## What is left out

- **LOD:** everything that describes the language is bundled: lemmas, n-rule
  forms, pronunciation (IPA), word class, gender, plurals, participles, senses
  with translations into German, French, English, Portuguese and Dutch, example
  sentences with their glosses, register and domain labels, expressions,
  synonyms, variants, usage and grammar notes, categories and the inflection
  tables. Left out are the map coordinates of place names, the identifiers of
  the sign-language videos, and the audio recordings, which are separate
  datasets of more than a gigabyte.
- **Guide:** the ten chapters of rules. The preface, the tables of letters and
  sounds and the essay on the history of the language are not included.
- **Other ZLS open data:** the search index of lod.lu, the audio and the
  speech-recognition datasets.

## Refreshing

The data is a snapshot. To rebuild it from the current official sources:

```bash
pip install -e ".[dev]"
python tools/build_data.py fetch        # official datasets and the guide PDF into build/sources/
python tools/harvest_spelling.py        # n-rule answers for every list form and its capitalised form (about fifteen minutes)
python tools/build_data.py compile      # writes the data folder and the guide chapters
python tools/build_extras.py fetch      # translated passages and state names
python tools/build_extras.py compile
python tools/build_grammar.py fetch     # the grammar's web edition
python tools/build_grammar.py compile
python tools/compare_live.py --examples 60000 --typos 300
pytest
python tools/build_packages.py
```

`fetch` refuses a guide PDF that differs from the edition the extraction was written for.
With these options `compare_live.py` sends only public example sentences and
generated typos to the live service; it also accepts text files, whose words
are then sent too. It must report no differences. Then raise the
version in the manifests and publish. A rebuild every month or two keeps new
words current.
