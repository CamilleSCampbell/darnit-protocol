---
dip: 2
title: Energy per output and compute budgets
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-10
---

# DIP-0002: Energy per output and compute budgets

## Summary

Add optional energy fields to each output in a reaction (`tokens_out`, `energy_wh`, `energy_basis`) and an optional `compute` budget to each study (`max_outputs`, `reuse_outputs`). Require a second, non-blockchain anchor for each signed head.

## Motivation

AI's electricity use is growing quickly: the International Energy Agency projects data centre demand to more than double by 2030, to around 945 TWh. Energy benchmarks rate models on efficiency but judge quality with machine metrics. darnit can pair energy with human judgment and publish which models people find funny, honest or helpful for the least energy. That rewards making small models good, not only making models bigger.

## Specification

- `outputs[].tokens_out` (integer, optional): tokens generated.
- `outputs[].energy_wh` (number, optional): energy to generate the output, in watt-hours.
- `outputs[].energy_basis` (enum, optional): `disclosed` (reported by the provider), `estimated` (from a published method), `measured` (by the study author on known hardware).
- `study.compute` (object, optional): `max_outputs` (integer, the most outputs the study will generate) and `reuse_outputs` (boolean, default true: each output is generated once and shown to many raters).
- Energy fields never change the outcome of `APPLY`.
- Each signed head is also published to at least one anchor that uses no blockchain.

## Rationale

Outputs are already referenced by hash, so reuse is natural: one output judged by 200 raters spreads its generation cost over 200 reactions. Recording `energy_basis` keeps disclosed, estimated and measured numbers from being mixed silently.

## Backwards compatibility

All new fields are optional. Schema version stays `0.1`.

## Test vectors

No change to outcomes. Schema tests cover the new optional fields.

## Privacy and dignity

None: the fields describe models, not raters.

## Security

A submitter could under-report energy. Leaderboards must show `energy_basis` and should prefer `measured` or third-party estimates for ranking.

## Open questions

- Which estimation method to standardise on for closed models.
- Whether to add a "worth it" signal type (for example `glad_i_asked`) as a standard signal.
