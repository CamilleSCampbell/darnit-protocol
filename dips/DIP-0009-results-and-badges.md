---
dip: 9
title: Signed results and the human-checked badge
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-11
requires: 7, 8
---

# DIP-0009: Signed results and the human-checked badge

## Summary

Define a small signed statement of what a study found (a **result**) and a badge that can be made from it: "human-checked · 214 verified humans". The result names the operator, the study, how many distinct verified people reacted, how often each output was picked, and the signed head of the log the reactions sit under. Anyone can check it against the operator's record. A result below the privacy floor is private and cannot become a badge.

## Motivation

A study's outcome had no standard form. Each operator would publish numbers its own way, and nothing tied a number on a web page back to a signed log.

A badge is how that tie becomes visible. A project that had real people judge its tagline, its error messages or its mascot's jokes can show it in one line of its README, and a reader can follow the badge to a file they can verify.

The risk is a badge that means nothing: "checked by 3 humans", or by nobody verifiable. So the rules for when a badge may exist are part of the format, not left to taste.

## Specification

Adds SPEC §10c. Schema: `schemas/result.v0.1.schema.json`. Reference: `results.py`, `badge.py`, `tools/badge.py`.

### 1. Result (`darnit.result/0.1`)

| Field | Meaning |
| --- | --- |
| `operator_id`, `study_id`, `commitment`, `question`, `task_type` | Which study, run by whom |
| `issued_at` | When the result was signed |
| `visibility` | `public` or `private` (§2) |
| `raters.distinct` | Distinct `rater_hash` values among the study's `ACCEPT` reactions |
| `raters.min_tier` | The study's `min_verification_tier` |
| `raters.methods` | Method names used (DIP-0008). Names only, no counts |
| `reactions.accepted`, `reactions.flagged` | Reaction counts |
| `tallies[]` | Per output: `output_hash`, `model`, `shown`, `picks` |
| `batches` | `from_k`, `to_k` and the `head_hex` of batch `to_k` |
| `label` | Optional badge label matching `^[a-z]{2,16}-checked$` |
| `key_id`, `sig_hex` | Signature |

A result MUST be computed from `ACCEPT` reactions only and MUST NOT contain reaction-level data. The signature is

```
Ed25519.Sign( sk, "darnit/result/0.1" || 0x00 || operator_id(32 bytes) || SHA256( canonical(result without key_id and sig_hex) ) )
```

### 2. Public and private

A result is **public** only if `raters.distinct >= 100` (the §9 privacy floor) and `raters.min_tier >= 1` (§6: tier 0 counts toward nothing public). Otherwise it MUST be marked **private**: it is feedback for the study's author and MUST NOT be published.

A result of any size MUST NOT be described as a win for one output from fewer than 200 distinct raters (§10).

### 3. Checking a result

In this order; the first failure decides the reason:

| # | Check | Reason on failure |
| --- | --- | --- |
| 1 | Valid against the schema, with `key_id` and `sig_hex` | `MALFORMED` |
| 2 | The operator record is valid (DIP-0007) | `RECORD:<reason>` |
| 3 | `operator_id` matches the record | `OPERATOR_MISMATCH` |
| 4 | If public: `raters.distinct >= 100` | `BELOW_PRIVACY_FLOOR` |
| 5 | If public: `raters.min_tier >= 1` | `UNVERIFIED_PUBLIC` |
| 6 | `raters.distinct <= reactions.accepted`, and for every tally `picks <= shown <= reactions.accepted` | `INCONSISTENT` |
| 7 | `key_id` is in the record and active at `issued_at` | `UNKNOWN_KEY`, `KEY_NOT_ACTIVE` |
| 8 | The signature verifies | `BAD_SIGNATURE` |
| 9 | If a signed head is supplied: it verifies (DIP-0007 §4), its `k` equals `batches.to_k` and its `head_hex` equals `batches.head_hex` | `HEAD:<reason>`, `HEAD_MISMATCH` |

Rows 4 and 5 apply even when the signature is good: an operator cannot sign its way past the floors.

### 4. Badge

A badge MAY be made only from a public result. Its text is

```
<label> | <raters.distinct> verified humans · darnit
```

with `label` defaulting to `human-checked`. A badge MUST NOT name a model, an output or a winner. It SHOULD link to the result file, published beside the operator record and the signed head. Two forms are defined: an SVG image, and a JSON file in the shields.io endpoint format (`schemaVersion`, `label`, `message`, `color`).

## Rationale

- **A statement, not a dataset.** Results are safe to publish because they hold only counts over at least 100 people.
- **The floors live in the verifier**, so "valid" always means "allowed to be public", and a forked tool cannot quietly drop them without failing the vectors.
- **Method names without counts** avoid publishing a small split (three people verified one way among a hundred).
- **The badge counts people, not approval.** "214 verified humans" is a fact. "Humans love it" is a claim the protocol has no business making.

## Backwards compatibility

New optional object and tools. No existing schema changes.

## Test vectors

`test-vectors/results.json`: a public result from a synthetic study of 214 raters with its signed head, a private result from 5, the expected badge text and shields JSON, and eight cases with reasons written by hand (`OK` public and private, `BELOW_PRIVACY_FLOOR`, `UNVERIFIED_PUBLIC`, `INCONSISTENT`, `BAD_SIGNATURE`, `OPERATOR_MISMATCH`, `HEAD_MISMATCH`). `examples/` holds the same public result, its operator record, head and badge so `tools/badge.py verify` can be tried directly. Tests also change each signed field in turn and expect `BAD_SIGNATURE`.

## Privacy and dignity

The 100-rater floor is enforced twice: when a result is built and when it is checked. Private results exist so that small groups can still be useful to the person who asked without anything about them being published. A study's author sees small counts; raters are told so before they answer.

## Security

- **Closed:** editing counts after signing; passing one operator's result off as another's; a badge for an unverified or tiny crowd.
- **Still trusts the operator** for the counts themselves, exactly as a signed head does. An operator that invents reactions can sign an invented result. What this DIP adds is that the claim is specific, attributable and permanent: it names the log head it rests on, so an operator caught rewriting that log (DIP-0007 §5) takes its badges down with it.
- **A badge image is only a picture.** The check is on the result file. Readers SHOULD follow the link.
