# Studies

Every study run on the darnit protocol gets a folder here: `studies/<group>-<short-name>/`.

| File | What it is | When |
| --- | --- | --- |
| `README.md` | Question, authors, raters, status, and the result once published | From the start |
| `study.json` | The study object (`schemas/study.v0.1.schema.json`) | Before launch |
| `COMMITMENT.md` | The commitment hash, and later the revealed spec and nonce (SPEC §7) | Before launch, revealed with results |
| `heads/` | Signed heads for the batches the study's reactions are in (`schemas/head.v0.1.schema.json`) | As batches close |
| `results.md` | Aggregate results only, meeting SPEC §9 and §10 | At the end |

Never commit participant data, rater pseudonyms, audio, free text, or holdout prompts in the clear.

Start from `_template/`.
