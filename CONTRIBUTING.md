# Contributing to the darnit protocol

darnit is meant to be run by more than one group. There are three ways to take part, and each one leaves your name in this repository.

## 1. Run a study (no code needed)

Bring a question about how people react to AI: is it funny, does it flatter, does it hold its ground, does the joke survive translation. We help you set it up as a darnit study, and it lives here under `studies/` with you as an author.

1. Open a **Study proposal** issue with your question, who the raters are (your class, your panel, or darnit's), and the language.
2. We draft the study file together and publish its commitment hash **before** any data comes in (preregistration, SPEC §7).
3. Reactions go through `APPLY`, are recorded in a signed log, and the result is published in your study's folder.

Three ways to run it, depending on how involved you want to be:

| | Who designs it | Who brings the raters | Whose log |
| --- | --- | --- | --- |
| **Hosted** | You | darnit (paid panel) | darnit's |
| **Your raters** | You | You (class, lab, community) | darnit's |
| **Your operator** | You | You | Your own (DIP-0007) |

## 2. Propose a change (DIP)

Copy `dips/TEMPLATE.md`, write your proposal, and open a pull request. See `dips/DIP-0001-process.md`. Changes to `SPEC.md`, the schemas or the test vectors need an accepted DIP.

## 3. Build an implementation

Write the protocol in another language (TypeScript, Go, Rust, ...) and check it against `test-vectors/`. Open an **Implementation** issue so it can be listed in the README. Matching every vector is the bar.

## Ground rules

- Two rules never change: only a verified human can react, and money never buys a score.
- No participant data in this repository: no Prolific IDs, no rater pseudonyms, no audio, no free text. Studies publish aggregate results that meet the privacy floors in SPEC §9.
- Holdout prompts are never committed in the clear.
- By contributing you agree your contribution is licensed as described in `LICENSE.md`.

## Credit

Study authors are listed in their study's `README.md` and in the README's table of studies. DIP authors are listed in the DIP header. Everyone who contributes is added to `CITATION.cff`.
