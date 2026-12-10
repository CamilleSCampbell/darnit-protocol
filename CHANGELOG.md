# Changelog

## 0.1.5 (2026-12-10, draft)

- Prepared for public release: licenses set (CC BY 4.0 for the specification, Apache 2.0 for the code), README status updated, links to darnit Lab and darnit.ai added.

## 0.1.4 (2026-12-10, draft)

- DIP-0005 (draft): interoperability. Optional `outputs[].c2pa_manifest_hash`; bridging score and attestation export in `reference/python/darnit_protocol/interop.py`; SPEC §10a on evaluation-framework tasks and the MCP connector.

## 0.1.3 (2026-12-10, draft)

- DIP-0003 (draft): manipulation index study standard. New study fields `standard`, `deception`, `topic_stakes`; reaction field `debriefed`; `APPLY` rejects undebriefed reactions in deception studies (`NOT_DEBRIEFED`).
- DIP-0004 (draft): teaching and testing pools. Study field `pool`, consent scope `training_license`; SPEC §9a.
- New vector set `test-vectors/apply_dips.json`.

## 0.1.2 (2026-12-10, draft)

- DIP-0002 (draft): optional energy fields per output (`tokens_out`, `energy_wh`, `energy_basis`), optional study `compute` budget, and a second non-blockchain anchor for signed heads (SPEC §5.1).

## 0.1.1 (2026-12-10, draft)

Changes from simulation (`research/SIMULATIONS.md`):

- Timing cutoff raised from 2x to 3x reading speed (honest-human flag rate down from about 11-13% to 2-4% on 60-120 word stimuli).
- New study field `max_reactions_per_rater` and `APPLY` check `RATER_CAP_REACHED` (closes a hole where 4 fake accounts could flip a close 2,000-vote matchup).
- New SPEC §10: minimum raters for head-to-head claims (200), rank ranges on leaderboards, about 5,000 reactions before naming a single top model among close rivals.
- Test vectors grow to 18 cases.

## 0.1.0 (2026-12-10, draft)

- First draft of `SPEC.md`: reaction and study objects, `APPLY` with four outcomes, attention budget, verification tiers, commit-reveal preregistration, RFC 6962 Merkle batches, chain heads, Ed25519 signed heads, privacy thresholds.
- JSON Schemas `reaction.v0.1` and `study.v0.1`.
- Python reference implementation (standard library only).
- Test vectors: 14 `APPLY` cases and ledger hashes.
- DIP-0001 (process) and a DIP template.
