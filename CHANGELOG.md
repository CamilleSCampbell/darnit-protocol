# Changelog

## 0.1.9 (2026-12-18, draft)

- DIP-0012 (draft): languages, from darnit's RQ12 study (Spanish, Ukrainian, Persian). Rater first language as `lang:` cohort labels; optional output fields `outputs[].lang` (BCP 47) and `outputs[].made_as` (`native`, `human_translated`, `machine_translated`, `literal`); fluency and funniness from separate raters; the 100-rater floor per language; language gap and "travels" (bridging across language groups); language-only world forks and canon across language communities. New standard signal `fluency`. Reference `languages.py`, tests in `tests/test_languages.py`.

## 0.1.8 (2026-12-18, draft)

- DIP-0010 (draft): worlds. New world, character and beat objects; committed voice schedules; binding studies with public overrides; provenance rules answering Moltbook's failures. Optional reaction field `outputs[].character_id` and optional study field `world` added to the schemas.
- `reference/python/darnit_protocol/worlds.py`: one twist on each open-source precedent. Rotating committed voices (AI Town), crowd-scored memories (Generative Agents), `character@model` Bradley-Terry ranking (Chatbot Arena), the canon crossover rule (Community Notes), skill pinning and remote-overwrite checks (Moltbook, OpenClaw), agent rehearsal reports (Agent-E), taste breakdowns (PRISM) and fan-voted world rules (Collective Constitutional AI). Tests in `tests/test_worlds.py`.
- `third_party/`: the nine upstream projects pinned as shallow git submodules, with licenses, what each does and the darnit twist. Not fetched by CI.
- DIP-0011 (draft): rulebooks. Every world publishes a `darnit.rulebook/0.1` (loop, knowledge, actions, stakes, cast, character, pacing, amend, forbidden), committed by hash. Fate-changing actions and exits always resolve by vote; characters see only their own secrets. New schema `rulebook.v0.1`, example `examples/rulebook.example.json`, reference `rulebooks.py` with a full episode loop (`run_episode`), tests in `tests/test_rulebooks.py`.
- DIP-0010 §9: real-world events. An event enters a world as one fact card (https source, facts from it only, severity, people off limits); grave events never enter; `too_soon` becomes a standard signal, and 25% of at least 30 raters pulls an event. `event_card_errors`, `too_soon_rate`, `must_pull_event`, `too_soon_by_model` in `worlds.py`.
- DIP-0011 §5: world forks. A rulebook may record `forked_from` (parent world, rules hash, version); `fork_rulebook`, `fork_changes` and `lineage` in `rulebooks.py`. A fork cannot waive the fixed rules.
- `integrations/concordia/`: run a Google DeepMind Concordia simulation with people making its story choices. `VoicedCharacter` logs lines as beats with committed voices; `HumanDecidedGameMaster` sends CHOICE prompts to a binding study. Tested against `gdm-concordia` 2.4.0. Concordia added to `third_party/`.
- `integrations/openclaw-skill/`: a skill that lets an agent audition lines for one character and never vote.

## 0.1.7 (2026-12-11, draft)

- DIP-0008 (draft): verification methods. Named methods (`sms`, `personhood:<provider>`, `paid_panel`, `cohort_code`) with fixed tiers; one pseudonym derivation from (method, subject) so one person is one rater; optional `rater.method` and `accepted_methods`; new `APPLY` row 10a (`METHOD_NOT_ACCEPTED`); offline one-time cohort codes; reference adapters for World ID (verify v4) and Human Passport (Stamps API v2). SPEC §6.1. Vectors in `test-vectors/verification.json`.
- DIP-0009 (draft): signed results and the human-checked badge. New `darnit.result/0.1` schema; public only from 100 distinct verified raters, enforced by the verifier; SVG badge and shields.io endpoint JSON; `tools/badge.py verify|make`. SPEC §10c. Vectors in `test-vectors/results.json`, a worked example in `examples/`.
- `ask-humans/`: a reference MCP server (ask_humans, get_reactions, close_ask, list_asks) with a local vote page, run as a small operator. No tool creates a reaction. Includes an agent skill.
- CI also installs `mcp` so the server tests run.

## 0.1.6 (2026-12-11, draft)

- DIP-0007 (draft): operators. Anyone can run and sign a darnit log. New `darnit.operator/0.1` record and `darnit.head/0.1` signed head schemas; operator id from the genesis key; key rotation by endorsement; the §8.4 signing message now names the operator; equivocation and chain checks; optional study field `operator_id`; SPEC §8.7. Reference code in `operators.py`, vectors in `test-vectors/operators.json`.
- DIP-0006 (draft): OpenTelemetry mapping. Export recorded reactions as `gen_ai.evaluation.result` events and import in-app thumbs up/down as draft `binary` reactions that still go through `APPLY`; SPEC §10b. Reference code in `otel.py`, vectors in `test-vectors/otel.json`.
- CI installs `cryptography` so signature vectors are generated and checked.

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
