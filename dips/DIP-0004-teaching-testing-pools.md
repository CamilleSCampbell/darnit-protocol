---
dip: 4
title: Teaching and testing pools
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-10
---

# DIP-0004: Teaching and testing pools

## Summary

Every study belongs to one of two pools. **Testing** studies (the default) feed public scores, and their reactions are never licensed for model training. **Teaching** studies may be licensed for training, and accept reactions only from raters who consented with `training_license`.

## Motivation

darnit's data can help models learn what people reflectively value: honesty over flattery, whether a reply was worth it later, how groups differ. But if labs train on the same data that scores them, the scores stop meaning anything (Goodhart's law). Training on raw human approval is also part of how assistants learned to flatter. Keeping the two uses apart protects the measurement and makes the training use explicit and consented.

## Specification

- Study field `pool`: `testing` (default) or `teaching`.
- Consent scope gains `training_license`.
- `APPLY` rejects a reaction to a teaching study unless its consent scope includes `training_license` (`REJECT CONSENT_SCOPE`).
- A prompt battery MUST NOT appear in both pools.
- Testing-pool reactions MUST NOT be included in any data license that permits training.

## Rationale

Separating pools at the study level is simple to audit: each batch's studies, and so its pool, are public.

## Backwards compatibility

Optional field; existing studies are testing studies. Schema version stays `0.1`.

## Test vectors

`test-vectors/apply_dips.json`: a teaching-pool reaction without `training_license` consent is rejected.

## Privacy and dignity

Training use is opt-in and named in the consent text. Players are told plainly which games feed training.

## Security

A licensee could leak training data into evaluation. Mitigations: holdout prompts in the testing pool, and comparing a model's scores on fresh prompts with its scores on older ones.

## Open questions

- Knowing what people value is not the same as caring about it, and this data is dual-use. Should teaching licenses carry use restrictions (for example, no persuasion-optimisation)?
- How a model should weigh groups that disagree is a human decision; the protocol only records the disagreement.
