# darnit protocol

**darnit standardizes the evidence of how verified people react to AI: who counts as a rater, what they consented to, when a study's rules were locked, and which reactions count. It records that evidence on proven transparency-log technology instead of inventing its own.**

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
| [`schemas/`](schemas/) | JSON Schemas for a reaction (`reaction.v0.1`), a study (`study.v0.1`), an operator record (`operator.v0.1`), a signed head (`head.v0.1`), a signed result (`result.v0.1`) and a world rulebook (`rulebook.v0.1`). |
| [`reference/python/darnit_protocol/`](reference/python/darnit_protocol/) | Reference implementation, Python standard library only (signing needs `cryptography`): schema checks, `APPLY`, Merkle trees, inclusion proofs, chain heads, commitments, bridging score, attestation export, OpenTelemetry mapping, operator records, signed heads and equivocation checks, verification methods, signed results and badges. |
| [`test-vectors/`](test-vectors/) | Sample inputs with the correct answers. Any implementation, in any language, should produce the same outcomes and the same hashes. |
| [`tests/`](tests/) | Runs the reference implementation against the vectors. |
| [`examples/`](examples/) | One valid study and one valid reaction. |
| [`dips/`](dips/) | darnit Improvement Proposals: how the protocol changes. |
| [`third_party/`](third_party/) | Nine open-source projects darnit builds on (AI Town, Generative Agents, Chatbot Arena, Community Notes, OpenClaw, Moltbook's skill files, Agent-E, PRISM, Concordia), pinned as submodules, each with the darnit twist on it. |
| [`integrations/`](integrations/) | Ready-to-use pieces for other tools, an OpenClaw skill that lets an agent audition lines for a world character, and a Concordia adapter that sends a simulation's story choices to people. |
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

9. **Worlds: AI writes the story, people decide what happens.** A world is a cast of characters voiced by hidden, rotating models. Story decisions come from signed vote results, a decision is canon only when rival fandoms agree, and every share links back to the log (DIP-0010, [`third_party/`](third_party/)). Each world publishes a hashed rulebook for how it runs: turns, what each character knows, what it can try, and how anyone leaves, which is only ever by vote. Anyone can fork a world to remix it or reproduce it exactly, and the fork records its parent (DIP-0011). Worlds can react to real news through sourced fact cards, and a "too soon" vote from the audience takes a reaction down (DIP-0010 §9).
10. **Languages: native speakers judge their own language.** Each output says what language it is in and whether it was written there or translated; a rater's first language decides which judgments count for which language. Every language has its own 100-rater floor, fluency and funniness come from different people, and results can show a model's language gap and whether its humor travels (DIP-0012). This came out of darnit's first multilingual study, in Spanish, Ukrainian and Persian.

Two rules never change: **an agent can submit, but only a verified human can react**, and **money never buys a score**.

## What darnit adds, and what it builds on

**darnit standardizes the evidence of how verified people react to AI: who counts as a rater, what they consented to, when a study's rules were locked, and which reactions count. It records that evidence on proven transparency-log technology instead of inventing its own.**

The ledger is not new. It follows RFC 6962 (Certificate Transparency) for Merkle trees and inclusion proofs, and OpenTimestamps for timestamps. What's new is the layer on top: the reaction object, verification tiers, consent and debrief rules, preregistration, minimum samples for public claims, and the `APPLY` checks that decide which reactions count.

## Related work

| Project | What it does | What darnit adds |
| --- | --- | --- |
| [Certificate Transparency (RFC 6962)](https://www.rfc-editor.org/rfc/rfc6962) | Public, append-only Merkle logs of TLS certificates. | Same log construction, applied to human reactions instead of certificates. |
| [Verifiable Evals](https://pypi.org/project/verievals/) | Signed, reproducible records of automated benchmark runs, in an RFC 6962 Merkle log with inclusion proofs. | The human side: verified raters, consent, preregistration and admission rules. Verifiable Evals scores with deterministic code; darnit records people. |
| [Verifiable AI Provenance Framework (VAP)](https://www.ietf.org/archive/id/draft-kamimura-vap-framework-03.html) | Individual IETF draft: an architecture for auditable AI decision trails built on SCITT, COSE and RATS. | A concrete record type for one kind of evidence VAP leaves out: how a verified person reacted to an AI output. A future DIP could express darnit reactions as SCITT signed statements. |
| [AI Evaluation Claim Preservation](https://www.ietf.org/archive/id/draft-abak-ai-evaluation-claim-preservation-01.html) | Individual IETF draft: requirements for keeping evaluation claims intact as records move between tools. | Human-produced evaluation records, with rater verification and consent kept attached. |
| [Inspect](https://inspect.aisi.org.uk/) | Open-source evaluation framework whose logs are a core research artifact. | Human-judged results. darnit already exports to Inspect (DIP-0005). |
| [PANEL](https://github.com/matteospanio/panel) | Self-hosted framework for human evaluation studies, with consent-version tracking and an append-only audit trail. | A public ledger anyone can verify without trusting the study's host, plus shared admission rules across studies. |
| Arena-style leaderboards (LMArena, Design Arena) | Large-scale pairwise human voting on AI outputs. | Published admission rules, preregistered studies, rank ranges and minimum samples, so the votes and the ranking can be checked from outside. |

If we've missed related work, please open an issue titled `related:`.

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
- A world engine. DIP-0010, DIP-0011, `worlds.py` and `rulebooks.py` define the rules, the math and the episode loop; running a world on AI Town is next.
- A TypeScript implementation.
- Scoring code (Bradley-Terry with cluster bootstrap, style control) as its own versioned package.

## For developers and agents

- **[`ask-humans/`](ask-humans/)** is an MCP server: your AI agent asks a question with a few options, real people pick on a small web page, and the agent reads back the counts. The agent cannot answer for them. An agent skill is included.
- **Badge:** `python3 tools/badge.py verify examples/result.example.json examples/operator.example.json --head examples/head.example.json` checks the example badge above; `make` writes the SVG and a shields.io endpoint file.
- **OpenTelemetry:** recorded reactions export as `gen_ai.evaluation.result` events (DIP-0006).
- **Worlds:** `darnit_protocol.worlds` has voice schedules, crowd-scored memories, character rankings, the canon rule, fan-voted world rules and skill pinning. [`integrations/openclaw-skill/`](integrations/openclaw-skill/SKILL.md) is a skill for agents that want to audition lines.

## Studies run on the protocol

| Study | Authors | Raters | Status |
| --- | --- | --- | --- |
| *Yours?* | Open a [Study proposal](../../issues/new/choose) | | |

Each study has a folder in [`studies/`](studies/) with its preregistration, signed heads and aggregate results.

## Contributing

Run a study, propose a DIP, or build an implementation in another language: see [`CONTRIBUTING.md`](CONTRIBUTING.md). To cite the protocol, use [`CITATION.cff`](CITATION.cff).

## License

The specification (`SPEC.md`, `schemas/`, `dips/`, `test-vectors/`, `examples/`, `research/`) is under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), so anyone can implement the protocol. The code (`reference/`, `tools/`, `tests/`) is under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0). See [`LICENSE.md`](LICENSE.md).
