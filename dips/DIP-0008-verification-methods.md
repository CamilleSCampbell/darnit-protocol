---
dip: 8
title: Verification methods and outside proof of personhood
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-11
requires: 7
---

# DIP-0008: Verification methods and outside proof of personhood

## Summary

Name the ways an operator can establish that a rater is one real person, and let outside proof-of-personhood systems (World ID, Human Passport and others like them) be one of those ways. Every method ends in the same place: a stable identifier for one person, from which the rater pseudonym is derived, so the same person is always the same rater and cannot vote twice by coming back. A study can say which methods it accepts.

## Motivation

Until now the tiers in §6 were tied to what darnit itself runs: SMS checks, a paid panel, classrooms. That blocks two things.

1. **Other operators (DIP-0007).** A lab or company running its own log needs a way to verify people that does not go through a darnit account.
2. **The wider proof-of-human ecosystem.** Systems now exist whose whole job is to show that an account is one unique person without saying who. An operator should be able to accept those instead of building its own check.

Example: a professor wants one class of 40 to judge AI-written headlines. She prints 40 one-time codes and hands them out. Each code is one verified person, on any study she runs, with no phone numbers collected.

Example: an open-source project wants strangers' reactions to count. It accepts a World ID proof. One person, one pseudonym, no account.

## Specification

Adds SPEC §6.1, changes the `rater_hash` row of §2, and adds row 10a to §4. Reference: `reference/python/darnit_protocol/verification.py`.

### 1. Methods

A method name matches `^[a-z][a-z0-9_]*(:[a-z0-9][a-z0-9-]*)?$`.

| Method | Tier | What the operator has checked |
| --- | --- | --- |
| `sms` | 1 | A phone number by SMS, plus behavioural checks |
| `personhood:<provider>` | 1 | A proof from an outside proof-of-personhood system that this is one unique person |
| `paid_panel` | 2 | Membership of a paid research panel, with attention and calibration checks |
| `cohort_code` | 3 | A one-time code the operator handed to a member of a known group |

An operator MUST assign exactly the tier of the method it used, and MUST list the methods it uses in its operator record (`verification.methods`). New methods are added by DIP.

### 2. Subject and rater pseudonym

Each method yields a **subject**: an identifier that is stable for one person under that method within the operator (a nullifier, an address, a phone number, a code number). The subject is never written into a reaction. The pseudonym is

```
rater_hash = "hmac:" + hex( HMAC-SHA256( K, "darnit/rater/0.1" || 0x00 || utf8(method) || 0x00 || utf8(subject) ) )
```

where `K` is the operator's rater key, stored apart from reaction data. Because method names cannot contain `0x00`, two different (method, subject) pairs never produce the same message.

A reaction MAY carry `rater.method`. A study MAY carry `accepted_methods`, a list of method names.

### 3. APPLY

New row, after row 10:

| # | Check | On failure |
| --- | --- | --- |
| 10a | If `study.accepted_methods` is present, `r.rater.method` is in it | `QUARANTINE` `METHOD_NOT_ACCEPTED` |

### 4. `personhood:<provider>`

For an outside system to qualify, a successful proof MUST give the operator an identifier that is (a) the same every time the same person proves to this operator, and (b) different for different people. The operator MUST use one fixed scope for rater checks (for World ID, one `action`), so that (a) holds across studies.

Two adapters are given as reference code:

- **`personhood:world-id`.** The operator's page obtains an IDKit result for its fixed action and forwards it unchanged to `POST /api/v4/verify/{rp_id}` on World's developer API. On success the subject is the returned `nullifier`.
- **`personhood:human-passport`.** The operator first authenticates control of an address (for example with Sign-In with Ethereum), then reads `GET /v2/stamps/{scorer_id}/score/{address}`. If `passing_score` is true the subject is the address.

The protocol does not endorse a provider. Which providers an operator accepts is part of what a reader weighs when trusting that operator (DIP-0007 §6).

### 5. `cohort_code`

For cohort `c` and code number `i` (0 to 65535):

```
tag  = first 6 bytes of HMAC-SHA256( K, "darnit/cohort/0.1" || 0x00 || utf8(c) || 0x00 || uint16_be(i) )
code = Crockford-base32( tag || uint16_be(i) )        13 characters, written XXXX-XXXX-XXXXX
```

Checking a code needs no stored list: recompute the tag. The operator records how many codes it issued per cohort and MUST refuse a code number beyond that. The subject is `c + "#" + i`. One-time use follows from §2 and row 7 of `APPLY`: the same code is the same rater.

## Rationale

- **One derivation for every method** means sybil resistance is exactly as good as the method, and `APPLY`'s duplicate and per-rater rules do the rest. No method needs its own "already voted" table.
- **Personhood credentials are tier 1, not higher.** They show uniqueness. They say nothing about attention or calibration, which is what tier 2 adds.
- **`accepted_methods` quarantines instead of rejecting**, matching the tier check: the reaction is still useful for research on how methods differ.
- **Stateless codes** suit a classroom: print, hand out, done.

## Backwards compatibility

`rater.method` and `accepted_methods` are optional. Reactions and studies without them behave as before, and all existing vectors are unchanged. Operators already deriving `rater_hash` as `HMAC(K, account_id)` keep their existing pseudonyms; the new derivation applies to raters verified under this DIP.

## Test vectors

`test-vectors/verification.json`: three pseudonym derivations, the tier of each method, three cohort codes, and six `APPLY` cases with outcomes written by hand (accepted method, personhood, method not listed, no method, tier checked before method, same person again). `tests/test_verification.py` also covers codes typed sloppily, codes from another cohort or operator, unissued code numbers, guessing, and both adapters against a stand-in for the provider's API.

The two outside adapters are written to the providers' published API references. They have not been run against the live services from this repository.

## Privacy and dignity

The subject (a phone number, an address, a nullifier) is the most identifying thing an operator touches. It MUST NOT be stored with reactions; only the pseudonym is. `rater.method` is not personal. Results (DIP-0009) list which methods were used, without counts per method, so that no released number covers a small group.

A proof-of-personhood system may ask people for biometrics or documents. An operator SHOULD always offer a method that does not, and MUST NOT make a biometric method the only way to take part.

## Security

- **Closed:** one person voting many times under one operator; a study silently mixing methods it did not intend.
- **Still open:** one person holding credentials in two systems gets two pseudonyms if the operator accepts both. Operators SHOULD accept as few methods per study as they need.
- **Codes** are only as good as the hand-out. A leaked sheet of codes is a leaked cohort; the operator can stop accepting that cohort by closing its studies.
- **Guessing a code** needs a 48-bit tag; operators SHOULD rate-limit attempts.
