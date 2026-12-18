# darnit for Concordia

[Concordia](https://github.com/google-deepmind/concordia) (Google DeepMind, Apache 2.0) runs generative agent simulations: a Game Master entity narrates the world and player entities act. This adapter keeps Concordia as the engine and lets **people, not the model, make the story's choices**, with every line and decision logged as darnit beats.

## What it does

| Piece | What it wraps | What changes |
| --- | --- | --- |
| `VoicedCharacter` | A Concordia player entity | Each free-text action is logged as a `line` beat with the character's id, its committed voice (DIP-0010 §4) and the text's hash. The agent itself is unchanged. |
| `HumanDecidedGameMaster` | The Game Master | Story choices (Concordia `CHOICE` action specs) go to a binding study through your `decide(question, options)` function. The winning option goes back into the simulation, and a `decision` beat records the signed result's hash. Engine bookkeeping (who acts next, whether to stop) stays with the Game Master. |
| `BeatLog` | | Collects the episode's beats in order, ready for the world log. |

## Use

```python
from darnit_concordia import BeatLog, HumanDecidedGameMaster, VoicedCharacter

log = BeatLog("wd_the_floor", episode=3)
kade = VoicedCharacter(kade_agent, "ch_kade", ["deepseek/chat", "v3"], log)
gm = HumanDecidedGameMaster(game_master, decide=run_binding_study, log=log)
# Build your Concordia simulation with `kade` and `gm` in place of the originals.
```

`run_binding_study(question, options)` is yours: open a darnit study with the options as branches, wait for it to close, and return `{"choice": <option>, "result_ref": "sha256:<signed result>"}`. If it returns no signed result, the Game Master raises instead of guessing.

To send only some choices to a vote, pass `ask_people=lambda spec: ...`.

## Notes

- Tested with `gdm-concordia` 2.4.0 and without Concordia installed (`tests/test_concordia_adapter.py`). With Concordia installed, both wrappers are subclasses of Concordia's `Entity`.
- It uses only Concordia's public entity interface (`name`, `act`, `observe`, `ActionSpec`), not its log format, so it should survive Concordia updates.
- Under a darnit rulebook (DIP-0011), give each wrapped character only the knowledge the rulebook allows: Concordia's own memory components decide what an agent sees.
