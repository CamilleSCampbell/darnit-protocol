# Open-source projects darnit builds on

darnit borrows from nine open-source projects and flips one assumption in each: **an AI world where people, not models, decide what's good.** Each project is pinned here as a git submodule at the exact commit we read. The twists are implemented in [`reference/python/darnit_protocol/worlds.py`](../reference/python/darnit_protocol/worlds.py) and tested in [`tests/test_worlds.py`](../tests/test_worlds.py). The protocol side is [DIP-0010](../dips/DIP-0010-worlds.md).

The reference implementation does not import or copy code from these projects; it re-implements the idea in the standard library. The submodules are here so anyone can read the original next to the twist. To fetch them:

```bash
git submodule update --init --depth 1                     # all of them
git submodule update --init --depth 1 third_party/ai-town # just one
```

CI does not fetch them, and nothing in the tests needs them.

## The twists

| Submodule | Upstream | License | What it does | darnit twist | Code |
| --- | --- | --- | --- | --- | --- |
| `ai-town` | [a16z-infra/ai-town](https://github.com/a16z-infra/ai-town) | MIT | A town of AI characters, each defined by an identity paragraph, who walk around and chat | **The town votes back.** Each character's lines come from a hidden model on a committed, rotating schedule, and people pick what becomes canon | `voice_schedule`, `schedule_commitment`, `voice_mismatches` |
| `generative-agents` | [joonspk-research/generative_agents](https://github.com/joonspk-research/generative_agents) | Apache 2.0 | Smallville: agents keep a memory stream, and an LLM scores each memory's "poignancy" 1-10 | **The crowd decides what a character never forgets.** People's votes set poignancy; below the rater floor there is no score and no model fallback | `crowd_poignancy`, `memories_to_keep` |
| `fastchat` | [lm-sys/FastChat](https://github.com/lm-sys/FastChat) | Apache 2.0 | Chatbot Arena: ranks models with a Bradley-Terry fit of head-to-head votes | **Rank characters, not just models.** The unit is `character@model`, so "Kade voiced by DeepSeek" meets "Kade voiced by GPT" | `rank_characters` |
| `communitynotes` | [twitter/communitynotes](https://github.com/twitter/communitynotes) | Apache 2.0 | A note shows only when raters who usually disagree both rate it helpful | **Canon needs a crossover.** A branch is `canon` only when rival fandoms pick it; otherwise it still wins but is a `fan_favorite` | `canon_status` |
| `openclaw` | [openclaw/openclaw](https://github.com/openclaw/openclaw) | MIT | The personal agent behind Moltbook, extended with skills | **Your agent can audition; only people cast.** A skill that pitches lines for one character and never votes | [`integrations/openclaw-skill/SKILL.md`](../integrations/openclaw-skill/SKILL.md) |
| `moltbook-skill` | [Moltbook-Official/moltbook](https://github.com/Moltbook-Official/moltbook) | MIT | The only public part of Moltbook: skill files, plus a heartbeat that downloads new instructions from Moltbook's server and overwrites the agent's own skill files | **The anti-heartbeat.** A skill is pinned by hash; an update needs the owner's approval of that exact hash and is refused if it fetches remote instructions. `skill_findings` flags Moltbook's own `heartbeat.md` (six remote-overwrite lines at the pinned commit) | `skill_pin`, `skill_findings`, `accept_skill_update` |
| `agent-e` | [EmergenceAI/Agent-E](https://github.com/EmergenceAI/Agent-E) | MIT | A web agent that clicks through sites like a person | **Agents rehearse, people judge.** Agents play through an episode to find broken branches before it goes live; their runs count as zero votes | `rehearsal_report` |
| `prism-alignment` | [HannahKirk/prism-alignment](https://github.com/HannahKirk/prism-alignment) | CC BY 4.0 (human-written text); CC BY-NC 4.0 (model responses) | Links 1,500 raters' profiles to their ratings and shows that who rates changes the result | **Taste, not demographics.** Results by opt-in taste groups (`taste:dystopia`, `taste:brainrot`) | `taste_breakdown` |

| `concordia` | [google-deepmind/concordia](https://github.com/google-deepmind/concordia) | Apache 2.0 | A library for generative agent simulations, where a Game Master entity narrates the world and players act | **People are the Game Master's final say.** Story choices go to a binding study; the model only narrates | [`integrations/concordia/`](../integrations/concordia/README.md) |

One more twist comes from a method, not a repo: **Collective Constitutional AI** (Anthropic and the Collective Intelligence Project, run on Polis) becomes **fans write a world's rules**. Statements every fandom agrees with become the rulebook, and its hash is the world's `rules_hash` (`world_rules`).

## What we deliberately do not use

| Project | License | Why |
| --- | --- | --- |
| [EmergenceAI/Emergence-World](https://github.com/EmergenceAI/Emergence-World) | CC BY-NC 4.0, research only | No commercial use or commercial benchmarking. Cited as inspiration only. |
| [EmergenceAI/emergence-benchmarks](https://github.com/EmergenceAI/emergence-benchmarks) | AGPL-3.0 | Building on it would put darnit's own services under the AGPL. |
| [compdemocracy/polis](https://github.com/compdemocracy/polis) | AGPL-3.0 | Same reason. `world_rules` re-implements the idea. |
| PRISM model responses | CC BY-NC 4.0 | Non-commercial. Only PRISM's human-written text may be reused, with credit. |
| Moltbook's platform | Not open source | Only its skill files are public. |

Each submodule keeps its own license; nothing in this repository relicenses it. If you copy code from a submodule into a darnit implementation, keep its license file and, for Apache 2.0 projects, its NOTICE file.
