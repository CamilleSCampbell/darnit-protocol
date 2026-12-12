---
dip: 7
title: Operators (anyone can run and sign a log)
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-11
---

# DIP-0007: Operators

## Summary

Make darnit a protocol anyone can run, not only a service darnit runs. An **operator** is whoever runs a darnit log: darnit itself, a university lab, a company collecting verified feedback on its own product. Each operator has an `operator_id` derived from its first public key, publishes an **operator record** listing its keys and how it verifies raters, and signs its daily chain heads with a message that names the operator. Anyone can check any operator's heads, catch an operator that shows different histories to different people, and decide which operators' results to count.

## Motivation

Until now SPEC §8.4 signed every head with `sk_darnit`. A developer could submit outputs to darnit or copy the format, but could not run their own log that others can check. That makes darnit an open format with a single operator, which is weaker than a protocol in two ways:

1. **Trust.** If only darnit can sign, everyone has to trust darnit. Certificate Transparency became infrastructure because many independent logs follow one spec and anyone can audit any of them.
2. **Adoption.** A lab or company that wants verified human feedback on its own outputs, under its own consent terms, needs to run the log itself.

Example: a university lab runs a preregistered humor study in Spanish on its own students (tier 3). It runs its own log, publishes signed heads, and its results can be compared with darnit's tier-2 panel on the same battery, with each result traceable to the operator that recorded it.

## Specification

Changes SPEC §8.4 and adds §8.7. Reference code: `reference/python/darnit_protocol/operators.py`.

### 1. Operator identifier

```
operator_id = "op:" + hex( SHA256( genesis_public_key ) )
```

where `genesis_public_key` is the operator's first Ed25519 public key, 32 raw bytes. The id never changes, even when keys rotate.

### 2. Operator record (`darnit.operator/0.1`)

Schema: `schemas/operator.v0.1.schema.json`. Required: `schema`, `operator_id`, `name`, `url`, `keys[]`, `verification`. Optional: `log_url`, `contact`, `conformance`.

- `keys[]`: each `key_id`, `alg` (`ed25519`), `public_key_hex`, `valid_from`, and optionally `valid_until`. `keys[0]` is the genesis key. Every later key MUST carry `endorsed_by` (the `key_id` of the key immediately before it) and `endorsement_sig_hex`, a signature by that key over:

  ```
  "darnit/key/0.1" || 0x00 || operator_id(32 bytes) || utf8(key_id) || 0x00 || new_public_key(32) || utf8(valid_from)
  ```

- `verification.tiers`: the tiers (§6) this operator assigns. `verification.methods`: how it establishes them (for example `sms`, `paid_panel`, `classroom`, `personhood_credential`).
- `conformance`: the spec version the operator implements and whether its implementation passes the test vectors.

A record is valid when `operator_id` matches the genesis key and every endorsement verifies. The operator publishes its record at `url` or `log_url` and in at least one other place.

### 3. Signed head (`darnit.head/0.1`), replacing the §8.4 message

Schema: `schemas/head.v0.1.schema.json`. Fields: `schema`, `operator_id`, `k`, `t_k`, `n_k`, `prev_head_hex`, `root_hex`, `head_hex`, `key_id`, `sig_hex`.

`head_hex` MUST equal `chain_head(prev_head, root, k, t_k)` from §8.3, which is unchanged. The signature is:

```
sig_k = Ed25519.Sign( sk, "darnit/head/0.1" || 0x00 || operator_id(32 bytes) || h_k || uint64_be(k) || utf8(t_k) || uint64_be(n_k) )
```

The domain prefix and the operator id mean a head signed for one operator never verifies for another, even if the two share a key.

### 4. Checking a signed head

In this order; the first failure decides the reason:

| # | Check | Reason on failure |
| --- | --- | --- |
| 1 | Has every field and `schema == "darnit.head/0.1"` | `MALFORMED` |
| 2 | The operator record is valid (§2) | `RECORD:<reason>` |
| 3 | `operator_id` matches the record | `OPERATOR_MISMATCH` |
| 4 | `head_hex` follows from `prev_head_hex`, `root_hex`, `k`, `t_k` | `HEAD_MISMATCH` |
| 5 | `key_id` is in the record | `UNKNOWN_KEY` |
| 6 | `valid_from <= t_k < valid_until` for that key | `KEY_NOT_ACTIVE` |
| 7 | The signature verifies | `BAD_SIGNATURE` |

Timestamps are compared as RFC 3339 UTC strings in the form `YYYY-MM-DDTHH:MM:SSZ`, which sort correctly as text. A chain of one operator's heads is unbroken when `k` runs 1, 2, 3, ... and each `prev_head_hex` equals the previous `head_hex`, starting from 32 zero bytes.

### 5. Equivocation

Two validly signed heads from the same operator with the same `k` and different `head_hex` are proof that the operator showed different histories to different readers. Anyone holding both MAY publish them. Readers SHOULD stop trusting that operator's results from that `k` on.

### 6. Studies, scores and tiers across operators

- A study MAY name its operator with the optional field `operator_id` (added to the study schema). Its reactions are recorded only in that operator's log.
- `rater_hash` pseudonyms are per operator (each has its own HMAC key), so one person may appear under two operators unlinked. A score that combines operators MUST report each operator's result separately alongside the combined one, and MUST list the operators it counts. The 200-rater floor for head-to-head claims (§10) applies within each operator.
- Verification tiers are claims made by the recording operator. A reader trusts a tier as much as they trust the operator's declared `verification.methods`.
- Every operator applies the same `APPLY`. The two fixed rules hold for every operator: only a verified human can react, and money never buys a score. An operator that breaks them is not running darnit.

### 7. darnit as an operator

darnit runs the first operator log under the same rules. It gets no special status in the protocol: its record, heads and keys are checked exactly like anyone else's.

## Rationale

- **Id from the genesis key** (as in many key-transparency designs) gives a stable, self-certifying name without a central registry.
- **Endorsement chains for rotation** let an operator replace a key without a third party, while a reader can still check that every key came from the original one.
- **No global registry in this DIP.** Which operators to trust is the reader's choice, recorded in the score itself. A shared list of known operators can come later as a Process DIP if it proves useful.
- **Same chain head formula.** Only the signature changes, so existing batch roots and chain heads in `test-vectors/ledger.json` stay valid.

## Backwards compatibility

The §8.4 signing message changes. No signed heads had been published under the old message, so nothing breaks in practice. `ledger.sign_head` and `ledger.verify_head` remain for the old message and are marked superseded. Reaction schema stays `0.1`; the study schema gains one optional field.

## Test vectors

`test-vectors/operators.json`, with expected reasons written by hand from this DIP: two operator records (one with a key rotation), a head-message encoding example, three record cases (`OK`, `OPERATOR_ID_MISMATCH`, `BAD_ENDORSEMENT`), seven head cases (`OK` before and after rotation, `KEY_NOT_ACTIVE`, `BAD_SIGNATURE` for a changed count, `HEAD_MISMATCH`, `BAD_SIGNATURE` for a head replayed as another operator, `OPERATOR_MISMATCH`) and a two-head chain. Tests also cover chain gaps and broken links, and equivocation (detected for two valid forks, not raised by a forged signature).

Signature tests need the optional `cryptography` package; schema and chain tests do not.

## Privacy and dignity

More operators means more places holding reaction data. Every operator is bound by §9 (consent scopes, the 100-rater release floor, the 60-day delay, no audio). Because pseudonyms are per operator, operators cannot link one person's reactions across logs by comparing `rater_hash` values.

## Security

- **Closed:** forged or replayed heads (domain-separated, operator-bound signatures); silent history rewrites (equivocation proofs); stale keys (validity windows).
- **New:** a Sybil operator that verifies nobody and inflates a model. Mitigations: per-operator reporting, declared verification methods, and the reader's explicit list of counted operators. Cross-checking tier-1 results against tier-2 panels (§6) applies across operators too.
- **Not covered yet:** consistency proofs between heads (§8.6) and automatic gossip of heads between operators. Both are future DIPs.
