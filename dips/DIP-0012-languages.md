---
dip: 12
title: Languages (who judges a joke in which language)
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-18
requires: 8, 9, 10
---

# DIP-0012: Languages

## Summary

A joke can land in one language and die in another. Most AI evaluation is in English, and most of what exists in other languages comes from translated benchmarks or values surveys, not from native speakers reacting to the actual output. This DIP says how darnit records judgments across languages so they can be checked:

1. **Native speakers judge their own language.** A rater's first language is a cohort label, `lang:<code>`. An output's language is `outputs[].lang`. A per-language claim counts only language-matched reactions.
2. **Every output says how it got into its language.** `outputs[].made_as` is `native`, `human_translated`, `machine_translated` or `literal`.
3. **Fluency and funniness come from different people.** A study that measures both splits its raters.
4. **Each language has its own floor.** The 100-rater public floor (SPEC §9, DIP-0009) applies per language.
5. **Results can report a language gap and how well a model travels.**

## Motivation: the first study

darnit's RQ12 pilot ("Does AI humor survive translation?", December 2026) asked native Spanish, Ukrainian and Persian speakers on Prolific to compare AI-written captions in blind pairs, half in English and half in their own language. Captions were either written natively or translated literally. 36 raters (12 per language) cast 432 votes.

Three things it showed shaped this DIP:

- **Rankings move between languages.** One model won 53% of its English matchups and 34% elsewhere. A single English leaderboard would have hidden that. → the **language gap** (§5).
- **Fluency swamped humor.** The more fluent caption won 88% of non-English rounds. But the same people scored fluency and picked the funnier caption, so the study can't say whether fluency *made* captions funnier or whether funnier captions *felt* more fluent. → **separate raters** (§3).
- **Twelve people per language is a pilot, not a finding.** → **per-language floors** (§4).

Recruiting was filtered by first language, not country. A Persian speaker in Toronto and one in Tehran are both inside the language. → **first language, not location** (§1).

## Specification

### 1. Rater language

- A rater's language is recorded as one or more cohort labels `lang:<code>`, using BCP 47 codes (`es`, `uk`, `fa`, `pt-BR`).
- It means the rater's **first language**, or one they say they are fully fluent in. It never means the country they are in.
- It comes from the verification method (DIP-0008): a paid panel's first-language screener, a self-declaration, or a short in-language check. Studies SHOULD say which in their preregistered definition.
- A reaction is **language-matched** when the rater holds the language of every output shown. Outputs without a language always match.

### 2. Output language and provenance

Two optional fields on each output (`reaction.v0.1`):

| Field | Values |
| --- | --- |
| `lang` | BCP 47 code of the text the rater saw. Falls back to the study's `attributes.lang`. |
| `made_as` | `native` (the model wrote it in that language), `human_translated`, `machine_translated`, `literal` (word-for-word translation, used as a baseline) |

If either field is set, both MUST be. A study comparing languages MUST record both, so "the joke didn't survive translation" and "the model can't joke in Persian" stay separate claims.

### 3. Fluency and funniness

A study that collects a fluency signal (`type: "fluency"`, value 1-5) and a funniness decision MUST either collect them from different raters, or mark its results `confounded: fluency`. `fluency_confounded()` lists the raters who gave both.

### 4. Per-language floors

- A public claim about one language needs at least 100 distinct, verified, language-matched raters **in that language**. Raters from other languages don't count toward it.
- A study below the floor in some language may still publish its other languages. The small one stays `"visibility": "private"` (DIP-0009) or is described as a pilot.
- Paid studies SHOULD pay the same for the same task in every language. Unequal pay changes who shows up, and then languages can't be compared.

### 5. Reporting across languages

Two standard numbers, both computed only from language-matched pairwise reactions. A round with no pick counts for neither side.

| Name | What it is |
| --- | --- |
| **Language gap** | A model's win share in a base language (usually `en`) minus its win share in all other languages pooled. Positive means funnier at home. |
| **Travels** | A model's lowest win rate across first-language groups that each have at least 200 raters: the bridging score (SPEC §10a) with `lang:` groups. A model travels when it wins everywhere, not just on average. |

A signed result (DIP-0009) MAY carry per-language rows; each row follows the floor in §4.

### 6. Worlds

- A world fork (DIP-0011 §5) MAY change only its language. `fork_changes` then shows `lang`, and the fork's lines are `made_as: native` unless translated.
- In a world with more than one language community, a decision becomes canon only when it wins in each language group that voted with at least the canon minimum (DIP-0010). One language's fans can't overrule another's alone.

## Reference implementation

`reference/python/darnit_protocol/languages.py`:

| Function | Does |
| --- | --- |
| `rater_langs`, `output_langs`, `language_matched` | Who speaks what, and whether a reaction counts for a language |
| `output_errors` | Checks `lang` and `made_as` go together and use known values |
| `win_shares_by_lang`, `language_gap` | Win share per model per language, and the gap |
| `travels` | Bridging score across `lang:` groups |
| `fluency_confounded` | Raters who scored both fluency and funniness, per study |
| `language_floors` | Matched raters per language, and whether each may be public |

Tests: `tests/test_languages.py`.

## Privacy

A first language is a cohort label like any other: it is never published per reaction, and per-language results follow the same floors as everything else. A language with fewer than 100 matched raters is never shown publicly on its own, which also protects small language communities from being singled out.

## Open questions

- Dialects: is `es-MX` its own group, or part of `es` with a sub-label?
- Code-switching: how should a joke that mixes two languages be labeled and judged?
- Should "travels" use a lower group minimum for languages where 200 native raters are hard to reach?
