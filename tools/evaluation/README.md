# Writing evaluation

These 100 author-written development prompts exercise preservation, correction,
translation, drafting and explanations. The key is provisional. It is separate
from the installed skill. A model with repository access can read the key, so
give the evaluator only the exported prompts and the skill under test.

From the project root, export the prompts and score the returned JSON.

```sh
python3 tools/evaluation/evaluate.py > prompts.json
python3 tools/evaluation/evaluate.py answers.json > report.json
```

Run the same prompts in fresh sessions with and without the skill. Record the
model, runtime, skill version, prompt grouping, duration and tool failures.
Use the proofreading instruction for the 80 drafts. Give the remaining 20
prompts as written. Combine the results as one JSON object with a string per ID.

The scorer measures exact preservation on 50 controls and exact repair on 30
drafts after Unicode composition. Inspect every difference for valid variants,
changes to the facts and unnecessary rewriting. For the 20 open answers, compare
anonymised pairs for meaning, idiomatic usage, tone, constraints and evidence.
Check citations against the named section or LOD sense. Multiple translations
may be equally good. Report these judgments separately from exact matches.

Test installation, automatic activation and latency in the intended host
separately. Success with a directly loaded skill does not establish any of them.
