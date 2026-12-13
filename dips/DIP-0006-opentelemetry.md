---
dip: 6
title: OpenTelemetry mapping
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-11
requires: 5
---

# DIP-0006: OpenTelemetry mapping

## Summary

Map darnit reactions onto OpenTelemetry's `gen_ai.evaluation.result` event in both directions. A recorded reaction can be exported as standard events that existing observability tools already read. In-app feedback a developer already collects (thumbs up or down on one response) can be imported as a draft darnit `binary` reaction, which then goes through `APPLY` like any other.

## Motivation

Developers already record feedback on AI outputs, but each tool stores it in its own format, and none of those formats says whether the rater was a verified human, whether the rules were fixed in advance, or whether the record has changed since. OpenTelemetry's GenAI semantic conventions define one shared event for evaluation results, `gen_ai.evaluation.result`, with `gen_ai.evaluation.name` required and `score.value`, `score.label` and `gen_ai.response.id` as standard attributes.

darnit should not ask developers to adopt a new pipeline. If a darnit reaction is also a valid OpenTelemetry evaluation event, a developer sees darnit results next to their own traces, in the tools they already run, with extra attributes that say what kind of judgment it was: who could make it, under which study, and how to prove it was recorded.

Example: a support-bot team already sends thumbs-down events to their tracing backend. They run one darnit study on the same responses with verified raters. Both kinds of feedback land in one dashboard; filtering on `darnit.scored = true` shows only the judgments that meet darnit's rules.

## Specification

Adds SPEC §10b.

### Export: reaction to events

A reaction MAY be exported only if its `APPLY` outcome is `ACCEPT` or `FLAG`. An export produces one event per item in `outputs[]`, named `gen_ai.evaluation.result`, with these attributes:

| Attribute | Value |
| --- | --- |
| `gen_ai.evaluation.name` | `"darnit/" + study_id` |
| `gen_ai.response.id` | The output's `output_hash` |
| `gen_ai.request.model` | The output's `model` |
| `gen_ai.evaluation.score.value` | See scoring table. Omitted when the task type has no score. |
| `gen_ai.evaluation.score.label` | See scoring table. Omitted with the value. |
| `darnit.schema` | The reaction's `schema` |
| `darnit.study_id` | `study_id` |
| `darnit.reaction_id` | `reaction_id` |
| `darnit.task_type` | `task.type` |
| `darnit.prompt_hash` | `task.prompt_hash` |
| `darnit.slot` | The output's `slot` |
| `darnit.model_version` | The output's `version` |
| `darnit.verification_tier` | `rater.verification_tier` |
| `darnit.blind` | `blind` |
| `darnit.outcome` | `ACCEPT` or `FLAG` |
| `darnit.scored` | `true` only for `ACCEPT` |
| `darnit.leaf_hash` | `"sha256:"` + hex of the reaction's Merkle leaf hash (§8.2) |
| `darnit.operator_id` | The recording operator (DIP-0007), when known |

Scoring, from the first decision signal (`choice`, `rank` or `binary`):

| Task type | `score.value` | `score.label` |
| --- | --- | --- |
| `pairwise` | 1.0 if this slot was chosen, else 0.0 | `preferred`, `not_preferred` |
| `rank` | `1 - position / (n - 1)` for a ranking of n outputs, position counted from 0 | `rank_1`, `rank_2`, ... |
| `binary` | 1.0 for `true`, 0.0 for `false` | `positive`, `negative` |
| other | omitted | omitted |

An export MUST NOT include `rater_hash`, cohort labels, `reading_speed_wpm`, any signal's `t_ms`, or free text. When the evaluated generation's span is known, the event SHOULD be parented to it, as the OpenTelemetry convention recommends.

### Import: in-app feedback to a draft reaction

An implementation MAY build a draft reaction from a `gen_ai.evaluation.result` event when:

1. `gen_ai.response.id` is the `sha256:` content hash of the output. A provider's opaque response ID is not enough, because the ledger references outputs by content.
2. `gen_ai.evaluation.score.value` is 1 (positive) or 0 (negative).

The draft is a `binary` reaction with one output in slot `A` and one signal `{"type": "binary", "value": <score == 1>, "t_ms": ...}`. The developer supplies `study_id`, prompt fields, model, version, `rater`, `consent`, `created_at` and `t_ms`.

The draft MUST then go through `APPLY`. Importing never sets or raises `verification_tier`, never sets `rater.kind`, and never skips a check. Feedback from an unverified user lands in `QUARANTINE`; feedback from an agent is rejected.

## Rationale

- **One event per output**, not one per reaction: OpenTelemetry evaluations describe a single response, and a pairwise judgment is two results about two responses. The shared `darnit.reaction_id` lets a reader regroup them.
- **`darnit.` namespace** for everything OpenTelemetry does not define, as the semantic conventions expect for vendor-specific attributes.
- **Content hash as the response ID** keeps darnit's rule that outputs are referenced by hash and makes the same output recognisable across tools.
- **Import builds only binary reactions.** Thumbs up/down is the feedback apps actually have. Pairwise and rank studies need darnit's blinding and ordering rules from the start, so they are not reconstructed from app logs.

## Backwards compatibility

New optional helpers only. No schema version changes. The OpenTelemetry GenAI conventions are still in Development status; if `gen_ai.evaluation.result` changes, this mapping is updated through a new DIP and the vectors are regenerated.

## Test vectors

`test-vectors/otel.json`: two exports (an `ACCEPT` pairwise reaction with an operator id, a `FLAG` reaction without one) and one import. `tests/test_vectors.py::TestOpenTelemetry` checks the export matches, the shape is right, no personal fields appear, the import is schema-valid, and imported feedback still goes through `APPLY` (tier 0 is quarantined, agents are rejected).

## Privacy and dignity

Exports carry the same fields as the DIP-0005 attestation plus the model and slot, and none of the fields that could re-identify a rater. Tracing backends often keep data for a long time and share it widely, so the exclusion list is a MUST, not a SHOULD.

## Security

Importing is the main new risk: an app could try to pass ordinary clicks off as verified judgments. That is closed by making the draft go through `APPLY` unchanged, with the tier taken only from the operator's own verification (DIP-0007 records which methods each operator uses).
