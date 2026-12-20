# Offline spelling and n-rule check

The `check` command uses the published editor's word-by-word logic on bundled
data. It runs offline. The optional `--review` mode adds editorial guidance
from the orthography guide. Neither mode edits the input.

## Data

- **Word list.** The official open dataset
  [Spellchecker: d'Wuertlëscht hanner spellchecker.lu](https://data.public.lu/datasets/spellchecker-dwuertlescht-hanner-spellchecker-lu/)
  (CC0, Zenter fir d'Lëtzebuerger Sprooch): every form of `lb_LU_unmunched.dic`,
  366,875 in the release of 13 November 2026.
- **n-rule metadata.** `tools/harvest_spelling.py` asked the public LOD API
  (`POST https://lod.lu/api/lb/spellchecker/check-words`, listed in the
  [API documentation](https://lod.lu/api/doc)) once for every list form, in the
  editor's own batches of 200. The answer per word is `correct`,
  `n_rule_applicable`, `n_rule_reversible`, the `n_rule_variant` and
  `n_rule_applicable_for_previous_word`. The service accepted all 366,875 forms;
  84,395 can drop their n and 79,418 can take one.
- **Capitalised forms.** A second pass asked for the capitalised form of every
  lower-case list form that is not a list form itself (166,280 forms, «Hien» for
  «hien»). The service accepts them all. It usually gives them the n-rule data
  of the lower-case word; for 487, mostly common function words, it gives none,
  and five have an answer of their own («Se» → «Sen»).
- **Suggestion tables.** The replacement (`REP`), similar-letter (`MAP`) and
  letter-order (`TRY`) tables of the dataset's `lb_LU.aff`.

`words-*.txt` stores one form per line, followed by flags only where needed:
`a…` (the form can lose its n, with the resulting form), `r…` (it can take one),
`p` (the service's answer for the *preceding* word differs from the general rule
below; 7 forms), `c` (the capitalised form has no n-rule data) and `C…` (the
capitalised form has its own answer).

## Mechanics

The contextual logic is the published editor's, as read from spellchecker.lu's
JavaScript (17 November 2026): a word that the service calls incorrect is a
spelling finding. Otherwise it is an n-rule finding when it can lose its n and
the following word asks for that, or when it can take an n and the following
word does not ask to drop it. Two words are only compared when nothing but
spaces separates them on one line; a hyphen, a quotation mark, punctuation or a
line break ends the comparison. Text is split at the editor's separator
characters and at any Unicode white space; accents typed as separate marks are
composed before the lookup. Rich-text editor state, ignore lists and replacement
history are not recreated.

For tokens that are not list forms the service's behaviour was measured and is
reproduced:

- Accepted without being listed: numbers, any single character, a capitalised
  form of a lower-case list word, and an all-capitals form of a list word.
- Whether the preceding word drops its n: kept before a, e, i, o, u, ä, ö, ü, é,
  ë and d, h, n, t, z; before a lower-case y followed by a consonant; before
  numbers by their spoken form (dropped before 4, 5, 6, 7 and what starts with
  them, so «de 5. Abrëll», «den 20. Abrëll»); before all-capitals abbreviations
  except those beginning with G, K, P, Q, V, W. Dropped otherwise. Before a
  single character it is kept only for a, e, i, o, u, d, h, n, t, z.

The service works word by word, so its findings are not always what the guide
asks for. It marks «hu si» although both spellings are official (6.2.1), «en
Job» although the n is spoken there (6.1.1), «de Wäin gëtt» (6.1.2.2), town
names (6.4), the parts of «Rendez-vous» and of web addresses, and the n-less
form «auszetippe» that it names itself as the n-rule form of «auszetippen». It
marks nothing before punctuation, where the n must stay (6.1.2.4), and never the
article «de». Those limitations also affect the raw check.

Suggestions for unknown words are computed locally from the word list, because
the service's suggestions need a request: capitalisation variants, the list's
own replacement table, similar letters and single slips (a dropped, doubled,
swapped, missing or wrong letter, a missing space), ranked by the size of the
change. Only when one slip finds nothing are two slips tried, for the first 40
distinct unknown words of a text, for words of 4 to 20 letters, and for at most
three seconds per text; a token of more than 40 characters gets no suggestions.

## Verification

`tools/compare_live.py` runs the editor's mechanics twice on the same public
text, once with the live service's answer for every word and once with the
bundled data, and fails on any difference. On 6 December 2026, with all 55,721
example sentences of LOD and ten Luxembourgish Wikipedia extracts (515,309 word
occurrences, 41,831 distinct): 1,288 spelling and 1,195 n-rule findings on both
sides, no difference.

For 900 generated typos of list words (one dropped, doubled, swapped or wrong
letter), the intended word was among the eight offline suggestions 900 times
(live: 886).

The comparison uses cached live answers (`build/live/`); delete the cache to ask
the service afresh. Automated tests use small invented word lists and never
contact the service. Live captures stay in the ignored `build/` folder.

## Limits

- The data is a snapshot (see [DATA.md](DATA.md)); words added to the official
  list later are unknown until the next rebuild.
- A single line break always ends the comparison of two words.
- Suggestion order can differ from the live service.

Both sides of that comparison use the local tokenizer and assembler. It measures
agreement with the service metadata on this sample. Editor rendering, token
boundaries and locally generated spelling suggestions need separate evaluation.

## Editorial review

Add `--review` for a separate editorial reading. The raw count remains in
`raw_findings_total`. The visible total counts review items, including forms to keep.
Raw token statuses remain available with `--tokens`. Review treats a hyphenated
form such as *Rendez-vous* as a single word if the word list accepts it. It uses
the whole word's n-rule metadata. Unrecognized chains retain the raw split.

* `verify` asks the editor to check an unlisted form or a general n-rule suggestion.
* `check_context` points out possible exceptions, including optional n before
  specific pronouns. The editor must establish the grammatical reading.
* `keep` applies when exact LOD headwords agree on a pronunciation that
  supports the current form under §6.1.1. The output cites the entry and IPA.
  This covers selected sound patterns such as /dʒ/ and /tʃ/. Missing or
  conflicting homograph readings cannot trigger this judgment. A name, an
  acronym or another pronunciation may still need individual review.
* `correct` proposes de/den with an ordinal day (1–31) and a written Luxembourgish
  month. It preserves the initial capital and checks neither calendar validity
  nor the intended date.

Email addresses, explicit web links, references such as LU-257 and simple inline code are skipped heuristically.
The draft stays unchanged, including in context excerpts. Names, multilingual
passages, real-word errors and grammar still require the assistant's judgment.
