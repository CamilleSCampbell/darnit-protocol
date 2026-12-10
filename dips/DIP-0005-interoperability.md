---
dip: 5
title: Interoperability with related protocols
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-10
---

# DIP-0005: Interoperability with related protocols

## Summary

Connect darnit to protocols that already work: C2PA content credentials on outputs, a Community Notes-style bridging score, a minimal attestation export, evaluation-framework tasks (such as Inspect) and a Model Context Protocol connector for agents.

## Motivation

Ethereum combined proven parts into a new layer. darnit's parts come from Certificate Transparency (the ledger) and OpenTimestamps (timestamps); this DIP adds the protocols around it, so builders can use darnit with tools they already run. None of those protocols records how AI output lands on a verified person, which is darnit's gap to fill.

## Specification

1. **C2PA.** `outputs[].c2pa_manifest_hash` (optional): `sha256:` hash of the output's C2PA manifest. Real-or-Not-style studies can then compare human guesses with the content's own provenance claim.
2. **Bridging score.** `bridge(m) = min_g winrate(m | g)` over audience groups `g` with at least 200 distinct raters (reference: `interop.bridging_scores`). Reported beside the overall score. Community Notes' matrix-factorisation method is a candidate upgrade in a later DIP.
3. **Attestation export.** `interop.to_attestation` emits study, prompt hash, output hashes, decision, rater tier and Merkle leaf hash. It MUST NOT include `rater_hash`, cohort, timing or any free text.
4. **Evaluation frameworks.** A study MAY ship as a task for an open evaluation framework (for example Inspect, from the UK AI Security Institute). The task generates outputs, submits them to darnit, waits for human reactions and reads back scores. The framework never creates reactions.
5. **Agents.** An MCP server exposes `submit_output` and `get_scores`. It has no method that creates a reaction.

## Rationale

Each integration meets builders where they already are: labs in evaluation frameworks, agent builders in MCP, crypto builders in attestations, media platforms in C2PA. The bridging score answers a known weakness of single leaderboards: a model can top them by pleasing its largest audience.

## Backwards compatibility

Optional fields and new helpers only. Schema version stays `0.1`.

## Test vectors

`tests/test_vectors.py::TestInterop`: bridging score takes the worst qualifying group and ignores groups under 200 raters; attestations contain no personal fields.

## Privacy and dignity

Group-level scores follow the 100-rater privacy floor and the 200-rater evidence floor. Attestations carry no pseudonyms.

## Security

A bridging score could be gamed by creating a small fake group; the 200-rater minimum and verification tiers raise the cost. C2PA manifests can be stripped or forged; they are recorded as claims, not ground truth.
