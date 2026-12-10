---
dip: 1
title: DIP purpose and process
author: Camille Campbell
status: Active
type: Process
created: 2026-12-10
---

# DIP-0001: DIP purpose and process

## What a DIP is

A darnit Improvement Proposal (DIP) is a short design document that proposes one change to the darnit protocol: the spec, the schemas, the test vectors, or this process. It is modelled on Ethereum's EIPs and Python's PEPs. DIPs are the record of how and why the protocol changed.

## Types

- **Core**: changes to `APPLY`, the reaction or study objects, the ledger, verification tiers or privacy rules. Needs new or updated test vectors.
- **Study standard**: a reusable study template (for example a glaze-flip study) that many authors can share.
- **Process**: changes to how DIPs or governance work.
- **Informational**: guidance that changes nothing normative.

## Lifecycle

```
Idea -> Draft -> Review -> Last Call (14 days) -> Accepted -> Final
                     \-> Withdrawn      \-> Rejected
```

1. **Idea.** Open an issue describing the problem.
2. **Draft.** Copy `TEMPLATE.md` to `dips/DIP-XXXX-short-title.md` and open a pull request. The editor assigns a number.
3. **Review.** Discussion on the pull request.
4. **Last Call.** A 14-day public comment period before acceptance.
5. **Accepted.** The editor merges it. Core DIPs are not Final until the reference implementation and test vectors pass.

## Rules every DIP must respect

A DIP that breaks one of these is out of scope:

1. Only a verified human can create a reaction.
2. Money never buys a score: `APPLY` and scoring never read who funded a study.
3. Accepted reactions are never edited or deleted, except through logged consent withdrawal.
4. Players in free games are never paid per reaction; paid panelists are always paid fairly.
5. No published statistic covers fewer than 100 distinct raters.

## Editors

While the protocol is young, the editor is the darnit maintainer. The goal, as in the whitepaper's governance section, is to move editorial power to a wider group as more builders use the protocol.
