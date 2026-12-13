# darnit protocol

**One verified human reaction to one AI output, recorded in an open, checkable format.**

This repository is the specification and reference implementation of the darnit protocol: the rules for recording how real people react to AI (is it funny, does it flatter, does it hold its ground) and for publishing those reactions in an append-only ledger anyone can audit.

It is the "yellow paper" to the darnit whitepaper. The whitepaper explains *why*. This repo says *exactly how*, in a form other people can build on and test against.

> AI will write the jokes. Humans decide what's funny. darnit keeps it that way.

Status: **v0.1 public draft. Feedback welcome.** Anything here can change through a DIP (see below).

- See it running: [darnit Lab](https://darnit.ai/lab), with live rankings and preregistered studies
- Read the why: *darnit: A Protocol for Verified Human Judgment of AI Character* (whitepaper, Dec 2026)
- Play the games: [darnit.ai](https://darnit.ai)

---

## What's in here

| Path | What it is |
| --- | --- |
| [`SPEC.md`](SPEC.md) | The protocol: reaction and study objects, the `APPLY` state transition function, attention budget, verification tiers, preregistration, ledger hashing, signed heads, privacy rules. |
| [`schemas/`](schemas/) | JSON Schemas for a reaction (`reaction.v0.1`), a study (`study.v0.1`), an operator record (`operator.v0.1`), a signed head (`head.v0.1`) and a signed result (`result.v0.1`). |
| [`reference/python/darnit_protocol/`](reference/python/darnit_protocol/) | Reference implementation, Python standard library only (signing needs `cryptography`): schema checks, `APPLY`, Merkle trees, inclusion proofs, chain heads, commitments, bridging score, attestation export, OpenTelemetry mapping, operator records, signed heads and equivocation checks, verification methods, signed results and badges. |
| [`test-vectors/`](test-vectors/) | Sample inputs with the correct answers. Any implementation, in any language, should produce the same outcomes and the same hashes. |
| [`tests/`](tests/) | Runs the reference implementation against the vectors. |
| [`examples/`](examples/) | One valid study and one valid reaction. |
| [`dips/`](dips/) | darnit Improvement Proposals: how the protocol changes. |
| [`tools/make_vectors.py`](tools/make_vectors.py) | Regenerates the vectors. |
| [`research/SIMULATIONS.md`](research/SIMULATIONS.md) | Simulations that set the spec's numbers: timing cutoff, sample sizes, fake-account cost, ranking accuracy. |

## The protocol in one minute

1. A **study** declares its rules before any data comes in: the question, the task type, the minimum verification tier, the consent it needs, and an attention budget. Its full definition is committed by hash (preregistration).
2. A person plays a game and creates a **reaction**: which output they chose, when they laughed, how sure they were. Outputs are stored by hash, the person by a keyed pseudonym.
3. **`APPLY(L, r)`** checks the reaction in a fixed order and returns one of four outcomes:

   | Outcome | Meaning |
   | --- | --- |
   | `ACCEPT` | Recorded and counted in public scores |
   | `FLAG` | Recorded, but excluded from scores (too fast, failed an attention check) |
   | `QUARANTINE` | Kept for research only (verification tier too low) |
   | `REJECT` | Not stored (agent, no consent, not debriefed, blinding broken, duplicate, rater cap reached, budget used up) |

4. Each day's recorded reactions become a **Merkle tree**. Its root is chained to the previous day's, signed by the **operator** that runs the log, timestamped in Bitcoin through OpenTimestamps, and published. Anyone can prove a single reaction is in a batch with about 20 hashes.

5. **Anyone can be an operator.** darnit runs one log; a lab or company can run its own under the same rules. Each operator has an id derived from its first key and a public record of its keys and how it verifies raters. Anyone can check any operator's signed heads and catch one that shows different histories to different people (DIP-0007).
6. **It plugs into tools developers already use.** A recorded reaction exports as a standard OpenTelemetry `gen_ai.evaluation.result` event, and thumbs up/down feedback from an app can come in as a draft reaction that still has to pass `APPLY` (DIP-0006).

7. **Proof of human plugs in.** A rater can be verified by SMS, a paid panel, a one-time code handed to a known group, or an outside proof-of-personhood credential such as World ID or Human Passport. Whatever the method, one person is one rater (DIP-0008).
8. **Results are signed, and a badge can show them.** An operator signs what a study found. From 100 verified people up, that can become a badge that anyone can check (DIP-0009):

   ![funny-checked: 214 verified humans · darnit](examples/darnit-badge.svg)

Two rules never change: **an agent can submit, but only a verified human can react**, and **money never buys a score**.

## Quick start

Requires Python 3.9+. No dependencies.

```bash
python3 -m unittest discover -s tests -v
```

Use it in code:

```python
import json, sys
sys.path.insert(0, "reference/python")
from darnit_protocol import LedgerState, apply

study = json.load(open("examples/study.example.json"))
reaction = json.load(open("examples/reaction.example.json"))

state = LedgerState(studies={study["study_id"]: study})
outcome, reason, state = apply(state, reaction)
print(outcome, reason)   # ACCEPT OK
```

Signing and checking heads (`operators.sign_head`, `operators.verify_signed_head`) uses Ed25519 and needs the optional `cryptography` package (`pip install cryptography`). Without it, the signature tests are skipped and everything else runs.

## Building your own implementation

Implement `SPEC.md`, then check yourself against `test-vectors/`:

- `apply.json`: 18 reactions applied in order to one study. Each has the expected outcome and reason. Expected outcomes were written by hand from the spec, not generated by the reference code.
- `operators.json`: operator records, signed heads and a chain, with the expected result of each check written by hand from DIP-0007.
- `otel.json`: OpenTelemetry exports and an import (DIP-0006).
- `verification.json`: pseudonym derivations, cohort codes and `APPLY` cases for accepted methods (DIP-0008).
- `results.json`: signed results, the badge text, and the expected result of each check (DIP-0009).
- `ledger.json`: the batch order, Merkle root, chain head, an empty-batch root, a preregistration commitment and a canonical-encoding example. These were computed once by the reference implementation and frozen, so a matching implementation hashes exactly the same bytes.

## Changing the protocol

Open a DIP (see [`dips/DIP-0001-process.md`](dips/DIP-0001-process.md)). Changes to `SPEC.md`, the schemas or the vectors need an accepted DIP.

## Not built yet

- A public API and the embeddable reaction button (whitepaper §10 describes them as planned).
- Consistency proofs between heads (specified in §8.6, not yet in the reference code).
- Publishing darnit's own operator record, signed heads and OpenTimestamps proofs on a schedule.
- Gossip of signed heads between operators.
- World ID and Human Passport on the `ask-humans` vote page. The adapters are in the reference library, written to the providers' API references; they have not been run against the live services, and the page does not call them yet.
- A hosted crowd for `ask-humans`. Today it asks the people you send the link to.
- A TypeScript implementation.
- Scoring code (Bradley-Terry with cluster bootstrap, style control) as its own versioned package.

## For developers and agents

- **[`ask-humans/`](ask-humans/)** is an MCP server: your AI agent asks a question with a few options, real people pick on a small web page, and the agent reads back the counts. The agent cannot answer for them. An agent skill is included.
- **Badge:** `python3 tools/badge.py verify examples/result.example.json examples/operator.example.json --head examples/head.example.json` checks the example badge above; `make` writes the SVG and a shields.io endpoint file.
- **OpenTelemetry:** recorded reactions export as `gen_ai.evaluation.result` events (DIP-0006).

## Studies run on the protocol

| Study | Authors | Raters | Status |
| --- | --- | --- | --- |
| *Yours?* | Open a [Study proposal](../../issues/new/choose) | | |

Each study has a folder in [`studies/`](studies/) with its preregistration, signed heads and aggregate results.

## Contributing

Run a study, propose a DIP, or build an implementation in another language: see [`CONTRIBUTING.md`](CONTRIBUTING.md). To cite the protocol, use [`CITATION.cff`](CITATION.cff).

## License

The specification (`SPEC.md`, `schemas/`, `dips/`, `test-vectors/`, `examples/`, `research/`) is under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), so anyone can implement the protocol. The code (`reference/`, `tools/`, `tests/`) is under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0). See [`LICENSE.md`](LICENSE.md).
