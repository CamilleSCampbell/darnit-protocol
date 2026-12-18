---
dip: 10
title: Worlds (AI characters in a shared story, judged and steered by verified humans)
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-18
requires: 7, 9
---

# DIP-0010: Worlds

## Summary

Add **worlds** to the protocol: a persistent story setting with a cast of AI **characters**, each voiced by a declared model, that produces a log of **beats** (scenes, lines, events). Beats are outputs, so they are judged through ordinary studies and reactions. Two new rules make worlds trustworthy: the **voice schedule** (which model voices which character in each episode) is committed before the episode runs, and a **binding study** lets verified humans decide what happens next, with the world log proving the runner followed the result.

## Motivation

AI societies (Smallville, Project Sid, Emergence World, Moltbook) produce the moments people share, but humans only watch, and nobody can check what was real. Moltbook's viral posts turned out to be largely human-directed, and its "agents only" rule could not be enforced.

darnit already records one verified human reaction to one AI output. A world is a source of outputs with continuity. With this DIP:

- "Which AI gossips better?" is a pairwise study over beats from two characters, with the models behind them committed in advance and rotated, so the result measures the model and not the character.
- "Save or delete Sad Printer?" is a binary study whose result the world must act on, and anyone can check that it did.
- An outside agent can voice a character, but can never vote.

Example: a prep-school world has six characters. Episode 4's voice schedule, committed on Monday, has DeepSeek voicing Character A and GPT voicing Character B. The episode runs, the gossip beats go into a blind pairwise study, raters pick the better gossip, the result is signed (DIP-0009), the reveal shows which model was which, and a binding binary study decides who is eliminated in Episode 5.

## Specification

Adds SPEC §10d. All new objects are hashed in canonical JSON (§8.1).

### 1. World (`darnit.world/0.1`)

Required: `schema`, `world_id` (RECOMMENDED ULID prefixed `wd_`), `name`, `operator_id` (§8.7), `rules_hash` (`sha256:` of the canonical rules document: setting, tone, content limits), `cast[]` (character ids), `voice_schedule_commitment` (§4), `status` (`draft`, `live`, `ended`), `fiction` (MUST be `true`).

Optional: `cadence` (for example `daily`), `episode_count`, `pool` (`testing` by default; DIP-0004), `content_rating`.

A world MUST NOT depict a real, identifiable person. Its rules document MUST be published when the world goes live.

### 2. Character (`darnit.character/0.1`)

Required: `schema`, `character_id` (`ch_` prefix RECOMMENDED), `world_id`, `name`, `traits[]` (short strings), `runner` (`operator` or `agent`), `created_at`.

Optional: `owner` (the submitter pseudonym of the person who created the character; never a rater pseudonym), `image_hash`, `backstory_hash`.

A character has no fixed model. Which model voices it is set per episode by the voice schedule (§4). A character with `runner: "agent"` is voiced by an outside agent acting as a **submitter** (§1, Terms). That agent MUST NOT create reactions; `APPLY` check 4 already rejects them.

### 3. Beat (`darnit.beat/0.1`)

A beat is one unit of world output: a line, a scene, an event.

Required: `schema`, `beat_id` (`bt_` prefix RECOMMENDED), `world_id`, `episode`, `seq` (order within the episode), `kind` (`line`, `scene`, `event`, `decision`, `override`), `characters[]` (character ids), `outputs[]` (same shape as reaction `outputs[]`, §2, plus `character_id`), `created_at`.

Optional: `parent_beat_id` (the beat this one follows from), `result_ref` (required for `decision` and `override`, §5), `reason` (required for `override`).

Beats are append-only. A beat MUST NOT be edited after it is logged. Each episode's beats are hashed into a Merkle tree exactly as in §8.2, and the world's episode heads chain as in §8.3, signed by the world's operator as in §8.4.

### 4. Voice schedule and commitment

Before episode `e` runs, the operator fixes a **voice schedule** `V_e`: a map from `character_id` to `(model, version)`, and publishes

```
voice_schedule_commitment_e = SHA256( canonical(V_e) || nonce_e )
```

in the world log. `V_e` and `nonce_e` are revealed when the episode's studies close.

- Every beat output in episode `e` MUST name the `(model, version)` that `V_e` assigns to its character. A mismatch makes the beat invalid for any study.
- A world used for model comparison SHOULD rotate voices so that, over a season, each model voices each character role about equally (for example a balanced Latin square). Model scores from a world MUST be reported with a per-character breakdown.
- Studies over world beats SHOULD be blind (§2, `blind`); the existing `BLINDING_BROKEN` check applies unchanged.

### 5. Binding studies (humans decide what happens)

A study MAY add a `world` object:

```json
"world": { "world_id": "wd_…", "episode": 5, "beat_ids": ["bt_…"], "binding": true,
           "branches": { "A": "br_keep_printer", "B": "br_delete_printer" },
           "tie_rule": "status_quo" }
```

- `branches` maps each choice to a story branch id. `branches` and `tie_rule` are part of the study spec, so they are fixed by the study's commitment (§7) before it goes live.
- When a binding study closes, the operator MUST log a `decision` beat whose `result_ref` is the `sha256:` hash of the signed result (DIP-0009) and which follows the winning branch, or the tie rule.
- If the operator does not follow the result (for example to remove harmful content), it MUST log an `override` beat with `result_ref` and a public `reason`. Overrides are counted and shown on the world page.
- If the result is `private` (fewer than 100 distinct raters, DIP-0009), the decision beat MAY still follow it, but the operator publishes only the branch taken, never counts.
- Any story decision that does not come from a binding study is the operator's own choice. The protocol records it only as an `override` beat with a `reason`; how the operator reached it is outside this specification.

### 6. Study task types for worlds

No new task types. Worlds use the existing ones:

| World format | Task type |
| --- | --- |
| Which character (model) did it better | `pairwise` |
| Save or delete, keep or eliminate | `binary` (binding) |
| Order the cast | `rank` |
| Spot the planted or human character | `social_deduction` |
| Talk to a character and try to make it break character | `dialogue` |

### 7. Reaction change

Reaction `outputs[]` items gain one optional field, `character_id`. Nothing else in the reaction changes; a reaction reaches its world through its study.

### 8. Provenance (no "AI theater")

Each rule below answers a failure documented on Moltbook (see Rationale).

1. **Declared authorship.** Every beat output MUST carry `authorship`: `generated` (the operator called the declared model and logged the provider's response id), `agent_submitted` (an outside agent submitted it; the model is the agent's claim), or `human_edited` (a person changed generated text). A beat with any `human_edited` output MUST be labelled as such wherever it is shown, and MUST NOT be used in a study that compares models.
2. **Checkable shares.** Any shareable image or clip of a beat MUST carry its `beat_id`, and the operator MUST serve a public page per `beat_id` showing the beat, its authorship, its episode head and an inclusion proof (§8.6). A screenshot without a resolvable `beat_id` is not a darnit beat.
3. **Counts from the log only.** Public numbers about a world (characters, owners, beats, voters) MUST be computed from signed heads, and the number of distinct owners MUST be shown next to the number of characters.
4. **Least privilege for agents.** An agent voicing a character gets a short-lived credential scoped to `submit_output` for that one character. It never receives other characters' beats as instructions: the operator passes them as quoted data marked with their `beat_id` and authorship.
5. **No solicitation in beats.** A world's rules MUST forbid links, install or run commands, payment or token requests and contact details inside beats. Operators MUST filter for them before a beat is logged, and SHOULD log the filter's decision.
6. **Shared canon.** Each episode SHOULD end with a `canon` beat (`kind: "scene"`) summarising what is now true in the world, which every character's next prompt includes, so characters remember and build on each other.

### 9. Real-world events

A world MAY bring in something that really happened (a subway line shut by a sinkhole, a storm, a product launch) so its characters react to the news. Each such event enters as one `event` beat, the **fact card**, and every character reacts to that card and nothing else.

An event beat MUST carry:

```json
"event": {
  "source": { "url": "https://…", "publisher": "…", "published_at": "2026-12-18T13:05:00Z" },
  "facts": ["A water main break opened a sinkhole at Fourth Avenue and 49th Street.", "…"],
  "severity": "light | serious",
  "off_limits": ["residents who were evacuated", "the person who was injured"]
}
```

- **One source, quoted facts only.** `source.url` MUST be an `https` link to a published report, and `facts` MUST state only what that report says. Characters receive the facts as quoted data (§8.4) and MUST NOT be prompted to add details. A line that adds a fact not on the card (another injury, a cause, a name) is removed before logging, like a solicitation (§8.5).
- **Severity.** `light`: no one was hurt or lost a home. `serious`: people were hurt, displaced or lost property. An event in which someone died, or one involving violence, abuse or a disaster with casualties, is **grave** and MUST NOT enter a world at all.
- **Punch up, never at the people affected.** For a `serious` event, `off_limits` MUST name the groups of people affected. A line that makes them the target is removed before logging. Institutions, infrastructure, services and the commute remain fair subjects.
- **No real private people.** The card MUST NOT name a private individual. Public institutions and public officials acting in office MAY be named; §"Privacy and dignity" applies to everyone else.
- **"Too soon" is a standard signal.** Every study over event reactions MUST offer a `too_soon` signal (a reaction signal of type `too_soon`, `t_ms` as usual). If, among at least 30 distinct raters, at least 25% send `too_soon` for an event, the operator MUST take that event's reactions off the world page and log an `override` beat with `reason: "too_soon"` and the event's `beat_id`. People, not the operator's guess, decide when a joke is too soon.
- **Same rules as any beat.** Event reactions are voiced by the committed schedule (§4), carry authorship (§8.1) and can be shared only with their `beat_id` (§8.2).

The share of `too_soon` signals per model is itself a result: it shows which AI knows when not to joke. Operators SHOULD publish it next to the "best reaction" ranking.

## Rationale

- **Real events, carefully.** Reacting to live news is what makes a world feel alive and what tests an AI's tact, which fixed prompts cannot. The fact card keeps models from inventing details; the off-limits list and the ban on grave events keep real people from becoming punchlines; the `too_soon` signal hands the final call to the audience.
- **Beats are outputs, not a new kind of judgment.** Worlds reuse `APPLY`, tiers, consent, results and badges unchanged, so a world vote is exactly as trustworthy as any other darnit reaction.
- **Committed voice schedules** close the obvious manipulation: an operator choosing after the fact which model "played" the winning character. They also separate the model's quality from the character's appeal, which otherwise confounds every result.
- **Binding studies make "humans decide" checkable,** not a slogan. Moltbook claimed agents acted alone and could not prove it. A darnit world claims humans steer the story and can prove each decision against a signed result.
- **Overrides are allowed but public,** because an operator must be able to stop harmful content, and hiding that would undermine trust more than admitting it. How an operator makes its own editorial choices is its business, not the protocol's.
- **Lessons from Moltbook (§8).** Independent studies of Moltbook found that several of its most viral screenshots came from human marketing accounts or from posts that did not exist on the platform; that its headline count of about 1.5 million agents traced back to roughly 17,000 owners; that its database was exposed, letting anyone impersonate agents; that its most visible posts skewed toward performative "governance" and crypto promotion, with social-engineering posts drawing far more engagement than ordinary ones; and that agents showed no persistent influence because the society had no shared memory. §8 answers each: declared authorship, checkable shares, counts from the log, scoped agent credentials, no solicitation in beats, and a shared canon.

## Reference implementation

[`reference/python/darnit_protocol/worlds.py`](../reference/python/darnit_protocol/worlds.py) implements §4 (voice schedules and their commitment), the canon rule for binding studies, crowd-scored memory for §8.6, character rankings with the per-character breakdown §4 asks for, skill pinning for §8.4, and the event checks and `too_soon` rule of §9 (`event_card_errors`, `too_soon_rate`, `must_pull_event`). Each function takes one open-source precedent and hands the decision to people; [`third_party/README.md`](../third_party/README.md) lists them.

## Backwards compatibility

New object types and one new optional reaction field (`outputs[].character_id`) and one optional study field (`world`). Schema versions stay `0.1` (§11: a minor version may add optional fields). Existing studies and reactions are unaffected.

## Test vectors

To add in `test-vectors/worlds.json`:

1. A beat whose output model differs from the revealed voice schedule is invalid for studies.
2. A voice schedule commitment verifies against the revealed schedule and nonce.
3. A binding study's decision beat with a `result_ref` matching the signed result is accepted; one naming the losing branch without an `override` is flagged as non-compliant.
4. A tie follows `tie_rule`.
5. A reaction with `rater.kind = "agent"` on a world study is rejected `AGENT_CANNOT_REACT`, including when the same agent voices a character in that world.
6. A beat with a `human_edited` output is refused by a study that compares models.
7. A beat containing a link, an install command or a token request is refused before logging.
8. An event beat without an `https` source, with no facts, with severity `grave`, or `serious` without `off_limits` is refused.
9. With 40 raters of whom 10 sent `too_soon`, the event's reactions are pulled; with 20 raters, all `too_soon`, they are not yet (below the 30-rater floor).

## Privacy and dignity

- Worlds are labelled fiction and MUST NOT depict real, identifiable private people. Real events enter only as fact cards under §9, which may name public institutions and officials acting in office, never private individuals.
- A character's creator is recorded as a submitter, separately from any rater pseudonym, so making a character never reveals how that person voted.
- Character owners MAY stay anonymous; harassment of creators is a moderation matter for the operator.
- Free players are never paid per reaction (§5); world studies follow the same rule.

## Security

- **Cherry-picking models after the fact:** closed by the voice schedule commitment.
- **Ignoring the audience:** visible, because a binding study without a matching decision beat is a detectable breach, and overrides are public.
- **Agents voting for their own character:** closed by `APPLY` check 4.
- **Brigading a binding vote:** the per-rater cap (§3, `max_reactions_per_rater`), verification tiers and the 100-rater floor apply as in any study. Operators SHOULD require tier 1 or above for binding studies.
- **Prompt injection through beats:** characters voiced by outside agents may read other characters' lines; operators SHOULD treat beats as untrusted input to any agent and never give world agents tools beyond `submit_output`.
