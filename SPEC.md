# darnit Protocol Specification v0.1 (draft)

*The darnit "yellow paper": the rules only. For the reasons behind them, read the whitepaper, "darnit: A Protocol for Verified Human Judgment of AI Character."*

Status: **Draft.** Version `0.1.7`. Changes go through DIPs (see `dips/DIP-0001-process.md`).

The key words MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

---

## 1. Terms

| Term | Meaning |
| --- | --- |
| **Reaction** | One verified human's response to one AI output (or one pair of outputs) inside one study. The protocol's atomic unit. |
| **Study** | A declared set of rules for collecting reactions: task type, prompts, signals, minimum verification tier, consent use, attention budget. Plays the role of a contract in Ethereum. |
| **Rater** | A human who creates reactions. Identified only by a pseudonym, `rater_hash`. |
| **Submitter** | A person, builder or AI agent that posts outputs to be judged. A submitter MUST NOT create reactions. |
| **Ledger state `L`** | The accepted reactions, registered studies, rater pseudonyms and the head hash of the batch chain. |
| **Batch** | The reactions accepted in one period (default: one UTC day), hashed into one Merkle tree. |
| **Operator** | Anyone who runs a darnit log and signs its heads (§8.7). darnit is one operator. |
| **Outcome** | The result of `APPLY`: `ACCEPT`, `FLAG`, `QUARANTINE` or `REJECT`. |

---

## 2. Reaction object

Schema: `schemas/reaction.v0.1.schema.json`. Required fields:

| Field | Type | Rule |
| --- | --- | --- |
| `schema` | string | MUST equal `"darnit.reaction/0.1"`. |
| `reaction_id` | string | Unique. RECOMMENDED: ULID prefixed `rx_`. |
| `study_id` | string | MUST name a registered study. |
| `task.type` | enum | `pairwise`, `rank`, `binary`, `free_text_match`, `dialogue`, `social_deduction`. MUST equal the study's `task_type`. |
| `task.prompt_id` | string | Identifies the prompt within the study's battery. |
| `task.prompt_hash` | string | `sha256:` + hex digest of the prompt text. |
| `task.stimulus_words` | integer, optional | Words the rater had to read before reacting. Used by the timing check. |
| `outputs[]` | array | Each item: `slot`, `model`, `version`, `output_hash`; optionally `tokens_out`, `energy_wh` and `energy_basis` (`disclosed`, `estimated`, `measured`), and `c2pa_manifest_hash` (hash of the output's C2PA content credential; DIP-0005). Outputs are referenced by hash, not stored as text. |
| `signals[]` | array | One entry per signal (`choice`, `laugh_tap`, `confidence`, `share`, `rank`, `highlight`, `too_soon`, `fluency`, ...). Each has `type` and `t_ms` (milliseconds from stimulus shown). Signals MUST NOT be merged at write time. |
| `rater.rater_hash` | string | `hmac:` + hex of `HMAC-SHA256(K, account_id)`. `K` MUST be stored separately from reaction data. For raters verified by a method (§6.1) the message is `"darnit/rater/0.1" \|\| 0x00 \|\| method \|\| 0x00 \|\| subject`. |
| `rater.method` | string, optional | How the tier was established (§6.1), e.g. `cohort_code`, `personhood:world-id`. |
| `rater.kind` | enum | `human` or `agent`. Reactions from `agent` MUST be rejected. |
| `rater.verification_tier` | integer 0 to 3 | See §6. |
| `consent.scope[]` | array of enum | Any of `aggregate`, `research_release`, `commercial_license`, `training_license`. |
| `debriefed` | boolean, optional | Required `true` in studies with `deception: true` (DIP-0003). |
| `consent.version` | string | Version of the consent text shown. |
| `blind` | boolean | Whether model identities were hidden when signals were recorded. |
| `reveal_t_ms` | integer or null | When model names were revealed to the rater, if ever. |
| `created_at` | string | RFC 3339 UTC timestamp. |

Optional: `rater.cohort[]`, `rater.reading_speed_wpm`, `quality.attention_passed`, `quality.calibration_passed`.

---

## 3. Study object

Schema: `schemas/study.v0.1.schema.json`. Required fields: `schema` (`"darnit.study/0.1"`), `study_id`, `question`, `task_type`, `prompt_battery`, `models[]`, `blind`, `min_verification_tier`, `signals_collected[]`, `consent_use` (the consent scope every reaction must include), `public_score`, `retries_allowed`, `status` (`draft`, `live`, `closed`), `commitment` (§7), `attention` (§5).

Optional: `operator_id` (the operator whose log records the study; §8.7), `accepted_methods` (verification methods that count; §6.1), `attributes` (topic, persona, pressure, difficulty, lang), `holdout` (boolean), `compute` (`max_outputs`, `reuse_outputs`; see §5.1), `pool` (`testing` or `teaching`; DIP-0004), `deception` (boolean; DIP-0003), `standard` (e.g. `manipulation-index/0.1`), `topic_stakes` (`low`; required by the manipulation-index standard), `max_reactions_per_rater` (integer; RECOMMENDED 20 or fewer for public leaderboards, so one account cannot cast many votes on the same model pair; see `research/SIMULATIONS.md`).

A study MUST be committed (§7) before its status becomes `live`.

---

## 4. State transition function

```
APPLY(L, r) -> (outcome, reason, L')
```

Checks run in this order. The first failing check decides the outcome.

| # | Check | On failure |
| --- | --- | --- |
| 1 | `r` is well formed against its schema version | `REJECT` `MALFORMED` |
| 2 | `r.study_id` names a study with `status == "live"` | `REJECT` `STUDY_NOT_LIVE` |
| 3 | `r.task.type == study.task_type` | `REJECT` `TASK_MISMATCH` |
| 4 | `r.rater.kind == "human"` | `REJECT` `AGENT_CANNOT_REACT` |
| 5 | `study.consent_use` is in `r.consent.scope`, and if `study.pool == "teaching"`, so is `training_license` | `REJECT` `CONSENT_SCOPE` |
| 5a | If `study.deception`, then `r.debriefed == true` | `REJECT` `NOT_DEBRIEFED` |
| 6 | If `study.blind`: `r.blind` is true, and `reveal_t_ms` is null or greater than every signal's `t_ms` | `REJECT` `BLINDING_BROKEN` |
| 7 | No accepted, flagged or quarantined reaction exists with the same (`rater_hash`, `study_id`, `prompt_id`) unless `retries_allowed` | `REJECT` `DUPLICATE` |
| 8 | The rater has fewer than `study.max_reactions_per_rater` non-rejected reactions in this study | `REJECT` `RATER_CAP_REACHED` |
| 9 | The study's attention budget is not exhausted (§5) | `REJECT` `BUDGET_EXHAUSTED` |
| 10 | `r.rater.verification_tier >= study.min_verification_tier` | `QUARANTINE` `TIER_BELOW_MINIMUM` |
| 10a | If `study.accepted_methods` is present, `r.rater.method` is in it (DIP-0008) | `QUARANTINE` `METHOD_NOT_ACCEPTED` |
| 11 | Timing: the first decision signal's `t_ms >= t_min` (below) | `FLAG` `TOO_FAST` |
| 12 | Quality: `attention_passed` and `calibration_passed` are not `false` | `FLAG` `QUALITY_CHECK_FAILED` |
| — | All checks pass | `ACCEPT` |

Meaning of outcomes:

- **ACCEPT**: written to the ledger and counted in public scores.
- **FLAG**: written to the ledger with a flag; excluded from public scores; available for research.
- **QUARANTINE**: kept in a separate research pool; never written to the public batch; never scored.
- **REJECT**: not stored.

ACCEPT and FLAG each draw one unit of the study's attention budget. QUARANTINE and REJECT draw none.

**Timing bound.** Let `w = task.stimulus_words` and `v = rater.reading_speed_wpm` (default 238). Then

```
t_min = 60000 * w / (3 * v)   milliseconds
```

that is, the time to read the stimulus at three times the rater's reading speed. (v0.1 drafts used twice; simulation showed that flagged about 11 to 13% of honest humans on 60 to 120-word stimuli. See `research/SIMULATIONS.md`.) If `stimulus_words` is absent, `t_min = 0`. The decision signal is the first signal of type `choice`, `rank` or `binary`.

**No edits.** `APPLY` never edits or deletes an accepted reaction. The single exception is consent withdrawal, which is itself logged as a `withdrawal` event that removes the rater's reactions from future scores and releases.

`APPLY` MUST NOT read who funded the study or the current score of any model.

---

## 5. Attention budget

Every study declares:

```json
"attention": { "cap": 2000, "price_usd": 0.25, "seconds_per_task": 12, "paid_panel": true }
```

- `cap`: the most reactions (ACCEPT plus FLAG) the study may draw.
- `price_usd`: price per reaction. For open studies and classroom studies it MAY be 0.
- `seconds_per_task`: declared and checked against reading time.
- `paid_panel`: if true, reactions come from paid panelists. **Players in free games are never paid per reaction.** Panelists MUST be paid at least the recommended rate of the panel provider and never below the local living wage.

The author deposits `cap * price_usd` before the study goes live. Unused budget is refunded when the study closes. A study that hits `cap` before reaching its preregistered sample MUST close and report itself as underpowered.

---

### 5.1 Compute budget and energy

A study SHOULD declare `"compute": {"max_outputs": N, "reuse_outputs": true}`: the most AI outputs it will generate, and whether each output is generated once and shown to many raters (the default). Outputs SHOULD carry `energy_wh` where the model's provider discloses it or it can be estimated, with `energy_basis` saying which. Leaderboards MAY then report human-judged quality per watt-hour. Energy fields never affect `APPLY`.

Each signed head (§8.4) SHOULD also be published to at least one anchor that uses no blockchain, so the ledger's integrity does not depend on Bitcoin alone.

## 6. Verification tiers

| Tier | Established by | Counts toward |
| --- | --- | --- |
| 0 | Anonymous visitor, bot checks only | Nothing public; quarantine and research only |
| 1 | Account with phone or SMS verification plus behavioural checks | Public leaderboards |
| 2 | Paid research panel with attention and calibration checks | Published studies and method validation |
| 3 | Known cohort: a classroom, campus node or recruited expert group | Cohort-specific boards and splits |

Tiers are labels, not a ladder of trust in every respect: tier 1 results SHOULD be checked against tier 2 panels, not assumed to agree.

### 6.1 Verification methods (DIP-0008)

A **method** is a named way of establishing a tier. An operator MUST assign exactly the tier of the method it used and list its methods in its operator record.

| Method | Tier | What the operator has checked |
| --- | --- | --- |
| `sms` | 1 | A phone number by SMS, plus behavioural checks |
| `personhood:<provider>` | 1 | A proof from an outside proof-of-personhood system (for example `personhood:world-id`, `personhood:human-passport`) that this is one unique person |
| `paid_panel` | 2 | Membership of a paid research panel, with attention and calibration checks |
| `cohort_code` | 3 | A one-time code the operator handed to a member of a known group |

Each method yields a **subject**: an identifier stable for one person under that method within the operator. The subject MUST NOT be stored in a reaction. The pseudonym is `HMAC-SHA256(K, "darnit/rater/0.1" || 0x00 || method || 0x00 || subject)`, so the same person is always the same rater. An operator MUST NOT make a biometric method the only way to take part. Reference: `reference/python/darnit_protocol/verification.py`.

---

## 7. Preregistration (commit-reveal)

Before a study goes live, its author publishes

```
c_s = SHA256( canonical(spec_s) || nonce_s )
```

where `spec_s` is the full study definition (battery, signals, exclusion rules, scoring code version) and `nonce_s` is 32 random bytes. The spec and nonce are revealed when results are published. Holdout prompts stay committed but unrevealed until retired.

---

## 8. Ledger

### 8.1 Canonical encoding

Objects are hashed in canonical JSON: UTF-8, keys sorted, no insignificant whitespace, no trailing zeros added to numbers (as produced by `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`). A future DIP SHOULD move to RFC 8785 (JCS).

### 8.2 Merkle tree (per batch)

Following RFC 6962 (Certificate Transparency):

```
leaf(r)      = SHA256( 0x00 || canonical(r) )
node(a, b)   = SHA256( 0x01 || a || b )
MTH([])      = SHA256( "" )
MTH([d])     = leaf(d)
MTH(D[0:n])  = node( MTH(D[0:k]), MTH(D[k:n]) ),  k = largest power of 2 < n
```

Leaves are ordered by `(created_at, reaction_id)`. Only ACCEPT and FLAG reactions enter a batch.

### 8.3 Chain head

```
h_k = SHA256( h_{k-1} || M_k || uint64_be(k) || utf8(t_k) )
h_0 = 32 zero bytes
```

where `M_k` is batch `k`'s Merkle root and `t_k` its RFC 3339 close time.

### 8.4 Signed tree heads (DIP-0007)

Each operator (§8.7) publishes one signed head per batch, a `darnit.head/0.1` object (`schemas/head.v0.1.schema.json`) with `operator_id`, `k`, `t_k`, `n_k`, `prev_head_hex`, `root_hex`, `head_hex`, `key_id` and `sig_hex`. `head_hex` MUST equal `h_k` from §8.3. The signature is

```
sig_k = Ed25519.Sign( sk, "darnit/head/0.1" || 0x00 || operator_id(32 bytes) || h_k || uint64_be(k) || utf8(t_k) || uint64_be(n_k) )
```

where `n_k` is the number of reactions in batch `k`, `operator_id(32 bytes)` is the operator id without its `op:` prefix, decoded from hex, and `sk` is the operator key active at `t_k`. A reader checks a head in the order given in DIP-0007 §4. Two validly signed heads from one operator for the same `k` with different `head_hex` are proof of misbehaviour (equivocation).

### 8.5 Timestamps and publication

Each signed head MUST be timestamped through OpenTimestamps (anchored in Bitcoin) and published to at least two independent places, for example this repository and a public timestamp calendar. Bitcoin is used as a clock, never as money.

### 8.6 Proofs

- **Inclusion proof:** an RFC 6962 audit path of about `log2(n)` hashes shows that one reaction is in batch `k`.
- **Consistency proof:** shows that the chain at head `k` extends the chain at head `j < k` unchanged.

### 8.7 Operators (DIP-0007)

An **operator** is anyone who runs a darnit log. darnit is one operator and has no special status.

- `operator_id = "op:" + hex(SHA256(genesis_public_key))`, where the genesis key is the operator's first Ed25519 public key (32 raw bytes). It never changes.
- Each operator publishes a `darnit.operator/0.1` record (`schemas/operator.v0.1.schema.json`): name, URL, keys with validity windows, and `verification` (the tiers it assigns and the methods it uses). Every key after the first MUST be endorsed by the key before it, over `"darnit/key/0.1" || 0x00 || operator_id(32) || utf8(key_id) || 0x00 || public_key(32) || utf8(valid_from)`.
- A study MAY name its operator in `operator_id`. Its reactions are recorded only in that operator's log.
- Every operator runs the same `APPLY`, and is bound by §9.
- Pseudonyms are per operator. A score that combines operators MUST list the operators it counts and report each one's result separately. The 200-rater floor in §10 applies within each operator.
- Verification tiers are claims made by the recording operator, read in light of its declared methods.

---

## 9. Privacy

- Reaction-level data is released only within its consent scope.
- No published statistic or released split may cover fewer than **100 distinct raters**.
- Reaction data from a battery is released no sooner than **60 days** after collection, and never while that battery is used for public scores.
- Audio is never released; only derived counts and outcomes.

---

## 9a. Teaching and testing pools (DIP-0004)

Every study belongs to one pool. Reactions from a **testing** study (the default) MUST NOT be licensed for model training; they keep public scores meaningful. Reactions from a **teaching** study MAY be licensed for training, and only from raters who consented with `training_license`. A battery MUST NOT appear in both pools.

## 10. Minimum samples for public claims

Simulation (`research/SIMULATIONS.md`) gives these working floors, to be revised with real data:

- A head-to-head result between two models SHOULD NOT be published as a win from fewer than 200 distinct raters; 100 raters giving one reaction each only reliably detect a win rate of about 64%.
- A leaderboard SHOULD show rank ranges, not single ranks, and SHOULD NOT name a single top model from fewer than about 5,000 reactions when the top models are close.
- The 100-rater rule in §9 is a privacy floor, not a sample-size rule.

## 10a. Interoperability (DIP-0005)

- **Bridging score.** For model `m` and audience groups `G` (cohort labels), `bridge(m) = min over g in G of winrate(m | g)`, counting only groups with at least 200 distinct raters. Reported beside the overall score.
- **Attestation export.** A recorded reaction MAY be exported as a minimal attestation (`reference/python/darnit_protocol/interop.py`): study, prompt hash, output hashes, decision, rater tier and the reaction's Merkle leaf hash. It never includes `rater_hash`, cohort or timing.
- **Evaluation frameworks.** A study MAY be packaged as a task for an open evaluation framework such as Inspect; the task generates outputs, submits them, and reads back scores. Human reactions always come from darnit; the framework never creates them.
- **Agents.** AI agents connect through a Model Context Protocol server that can submit outputs and read public scores, and has no method that creates reactions. A reference server is in `ask-humans/`: an agent asks, people answer on a web page, and the agent reads the counts.

## 10b. OpenTelemetry (DIP-0006)

- **Export.** An `ACCEPT` or `FLAG` reaction MAY be exported as one OpenTelemetry `gen_ai.evaluation.result` event per output, with `gen_ai.evaluation.name = "darnit/" + study_id`, `gen_ai.response.id = output_hash`, `gen_ai.request.model`, a score (pairwise 1/0, rank `1 - pos/(n-1)`, binary 1/0) and `darnit.*` attributes including `darnit.scored` (true only for `ACCEPT`), `darnit.leaf_hash` and, when known, `darnit.operator_id`. Reference: `reference/python/darnit_protocol/otel.py`.
- An export MUST NOT include `rater_hash`, cohort labels, reading speed, signal timing or free text.
- **Import.** In-app feedback (a `gen_ai.evaluation.result` with score 1 or 0, whose `gen_ai.response.id` is the output's `sha256:` content hash) MAY be turned into a draft `binary` reaction. The draft MUST go through `APPLY` unchanged; importing never sets `rater.kind` or raises `verification_tier`.

## 10c. Signed results and badges (DIP-0009)

- A **result** (`darnit.result/0.1`, `schemas/result.v0.1.schema.json`) is an operator's signed statement of what one study found: distinct raters, the study's minimum tier, methods used (names only), reaction counts, per-output `shown` and `picks`, and the signed head (§8.4) the reactions sit under. It is computed from `ACCEPT` reactions only and holds no reaction-level data. Signature: `Ed25519.Sign(sk, "darnit/result/0.1" || 0x00 || operator_id(32 bytes) || SHA256(canonical(result without key_id and sig_hex)))`.
- A result is `public` only with at least 100 distinct raters (§9) at a minimum tier of 1 or above (§6). Otherwise it MUST be marked `private`: feedback for the study's author, not for publication. A checker MUST refuse a public result below either floor even if its signature is good.
- A **badge** MAY be made only from a public result. Its text is `<label> | <N> verified humans · darnit`, where the label defaults to `human-checked`. It MUST NOT name a model, an output or a winner, and SHOULD link to the result file. Reference: `results.py`, `badge.py`, `tools/badge.py`.

## 11. Versioning

- `schema` strings carry a major.minor version. A minor version MAY add optional fields. A major version MAY change required fields.
- Every public score records the batch range it was computed from and the version of the scoring code.
- This document changes only through accepted DIPs.
