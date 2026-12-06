# Bundled data

LëtzTools reads official references that are packaged with the skill in
`skills/luxembourgish-writing/data/` and, for the orthography guide, also in
`skills/luxembourgish-writing/references/orthography/`. `SOURCES.json` in the
data folder records, for each source, the dataset page, the exact resource, its
publication date and what was produced from it.

| Bundled files | Source |
| --- | --- |
| `words-*.txt`, `suggest.json` | [Spellchecker: d'Wuertlëscht hanner spellchecker.lu](https://data.public.lu/datasets/spellchecker-dwuertlescht-hanner-spellchecker-lu/) (CC0) and the n-rule answers of the [public LOD API](https://lod.lu/api/doc) for every form |
| `lod-*.json` | [LOD – Linguistesch Daten](https://data.public.lu/datasets/letzebuerger-online-dictionnaire-lod-linguistesch-daten/) (CC0) |
| `forms-*.json` | [LOD – Flexiounstabellen](https://data.public.lu/datasets/letzebuerger-online-dictionnaire-lod-flexiounstabellen/) (CC0) |
| `orthography.json`, `references/orthography/*.md` | [D'Lëtzebuerger Orthografie](https://zls.gouvernement.lu/lb/orthographe.html), 6th edition, the official guide as published on the ZLS site |

All four are published by the Zenter fir d'Lëtzebuerger Sprooch (the guide
together with SCRIPT). Details: [spelling](SPELLCHECKER-SOURCE.md),
[orthography guide](ORTHOGRAPHY-SOURCE.md).

Data files are split so that none exceeds 4 MB, use only `.txt` and `.json`, and
the dictionary files hold one entry per line so a lookup scans them without
loading everything. Nothing is generated or inferred: dictionary entries,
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
- **Other ZLS open data:** the search index of lod.lu repeats what is here; the
  audio, speech-recognition and translation datasets are not part of LëtzTools.

## Refreshing

The data is a snapshot. To rebuild it from the current official sources:

```bash
pip install -e ".[dev]"
python tools/build_data.py fetch        # official datasets and the guide PDF into build/sources/
python tools/harvest_spelling.py        # n-rule answers for every list form and its capitalised form (about fifteen minutes)
python tools/build_data.py compile      # writes the data folder and the guide chapters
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
