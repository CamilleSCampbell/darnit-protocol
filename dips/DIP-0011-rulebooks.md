---
dip: 11
title: Rulebooks (how a world runs)
author: Camille Campbell
status: Draft
type: Core
created: 2026-12-18
requires: 10
---

# DIP-0011: Rulebooks

## Summary

DIP-0010 says how a world is recorded, voiced and voted on. This DIP says how a world **runs**. Every world publishes a **rulebook** in one standard shape, commits to it by hash before a season starts, and changes it only by fan vote. The protocol also fixes the order of an episode. What each world puts in its rulebook is up to the world: one can be a cutthroat contest, another a gossipy workplace. Every rulebook is equally checkable.

Two rules hold in every world, whatever its rulebook says:

1. **Characters propose; people decide.** Anything that changes another character's fate (eliminating, exiling, betraying, firing, injuring, stealing, exposing) resolves by a binding vote (DIP-0010 §5), never by a model or by the operator alone.
2. **A character knows only what it is allowed to know.** When it speaks, it sees canon, the scene, its own traits, its own recent memories and its own secrets, never another character's.

## Motivation

Without rules for how a world runs, "people decide" is only as true as the operator's goodwill. An operator could let a model decide who leaves, give one character another's secrets, or change the rules mid-season to favor a sponsor's character. A published, hashed rulebook makes each of those visible. It also makes worlds comparable: a lab can see exactly what its model was asked to do in each world.

## Specification

### 1. The rulebook object (`darnit.rulebook/0.1`)

Schema: [`schemas/rulebook.v0.1.schema.json`](../schemas/rulebook.v0.1.schema.json). Example: [`examples/rulebook.example.json`](../examples/rulebook.example.json).

| Section | Answers | Fields |
| --- | --- | --- |
| `loop` | How an episode runs | `turn_order` (`fixed`, `rotating`, `shuffled_committed`), `lines_per_turn` (1-10), `ghosts_speak` |
| `knowledge` | What a character knows | `memory_size` (recent memories shown), `secrets` (whether characters hold private facts) |
| `actions` | What a character can try | `name` and `resolves_by` (`vote` or `free`) for each action |
| `stakes` | How a character leaves | `exit_by` (always `vote`), `max_exits_per_episode`, `after_exit` (`gone` or `ghost`) |
| `cast` | Who is in the world | `created_by` (`operator` or `members`), `max_per_owner`, `max_cast`, `join` (`season_start` or `any_episode`) |
| `character` | Staying in character | `traits_locked`, `break_character` (`reject_line` or `flag`) |
| `pacing` | How fast it moves | `vote_hours`, `episodes_per_season`, `cadence` |
| `amend` | How rules change | `by` (always `fan_vote`), `threshold` (0.5-1), `between_seasons_only` |
| `forbidden` | What can never appear | At least `real_people`, `links`, `run_commands`, `payment_requests`, `contact_details` (DIP-0010 §8.5) |

A rulebook is valid only if it passes the schema and:

- every action named `eliminate`, `exile`, `betray`, `fire`, `injure`, `steal` or `expose` has `resolves_by: "vote"`;
- `forbidden` includes the five required items;
- `max_per_owner` is not above `max_cast`.

The world's `rules_hash` (DIP-0010) is `SHA256(canonical(rulebook))`. A beat produced under a rulebook other than the one the world committed to is invalid for any study.

### 2. The episode loop

Every episode runs in this order. Each step is a beat in the world log.

1. **Setup.** A `scene` beat states the situation and the decision people will make.
2. **Turns.** Speakers are the active characters, plus ghosts if `ghosts_speak` is true, ordered by `turn_order`. `shuffled_committed` orders by `SHA256(nonce || episode || character_id)`, with the nonce committed before the episode. Each speaker writes `lines_per_turn` `line` beats, voiced by the model the committed voice schedule assigns it (DIP-0010 §4). The writer receives only the character context (§3).
3. **Vote.** The decision's branches go to a binding study. Before it opens, the operator checks every branch against the rulebook: no branch may remove more than `max_exits_per_episode` characters or remove a character who is not active.
4. **Decision.** When the study closes, a `decision` beat records the winning branch and the signed result's hash (`result_ref`). With no signed result there is no decision beat, and the episode does not advance.
5. **Canon.** Characters removed by the branch take the `after_exit` status. A canon `scene` beat records what is now true, and every active character adds it to its memories.

### 3. Character context

When a character speaks, its writer receives exactly:

```json
{ "character_id": "…", "traits": [], "scene": "…", "canon": [],
  "memories": ["the last memory_size items"], "secrets": ["only if knowledge.secrets"] }
```

Other characters' lines reach it only as canon or as quoted data with their `beat_id` (DIP-0010 §8.4). It never receives another character's memories or secrets.

### 4. Amending rules

A rule change is a new rulebook `version`, adopted only by a fan vote at or above `threshold` in every fandom with enough voters (`world_rules` in the reference code does this count). If `between_seasons_only` is true, the new version takes effect at the next season. Every version stays in the log, so anyone can see what changed and when.

## Rationale

- **Shape, not content.** The protocol can't know what makes a good story, and it shouldn't try. It fixes only what has to be checkable: who decides fate, what each character knows, and that the rules can't change in secret.
- **Fate by vote** is the whole point of darnit worlds. A world where a model decides who leaves is an AI society for people to watch; darnit is one people run.
- **Ghosts** let a removed character keep a voice (as a narrator, a spirit, a former employee) without a vote, which keeps players attached after a loss.
- **Committed shuffles** stop an operator from quietly giving a favored character the last word.

## Reference implementation

[`reference/python/darnit_protocol/rulebooks.py`](../reference/python/darnit_protocol/rulebooks.py): `rulebook_errors`, `rulebook_hash`, `turn_order`, `character_context` and `run_episode`, which runs one episode end to end with a writer function (a model in production) and a decide function (a closed binding study). Tests: [`tests/test_rulebooks.py`](../tests/test_rulebooks.py).

## Backwards compatibility

A new object type. Nothing existing changes.

## Security and privacy

- `forbidden` and the episode loop apply on top of DIP-0010 §8, not instead of it.
- Secrets are fiction about characters, never facts about the people who own them.
- `break_character: "reject_line"` lets an operator drop a line in which a model steps out of its role (for example, to address the audience as an AI). The dropped line is logged as a filter decision, not as a beat.
