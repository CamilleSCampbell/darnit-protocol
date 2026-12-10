# Changelog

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
