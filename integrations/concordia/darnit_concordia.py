"""Run a Concordia simulation under a darnit rulebook, with people deciding.

Concordia (Google DeepMind, Apache 2.0) runs generative agent simulations in
which a Game Master entity narrates the world and player entities act. This
adapter keeps Concordia as the engine and adds what darnit is for:

- `VoicedCharacter` wraps a Concordia player entity. Every free-text action
  becomes a darnit `line` beat with its character id, its committed voice
  (DIP-0010 §4) and the hash of the text.
- `HumanDecidedGameMaster` wraps the Game Master. Story choices (Concordia
  CHOICE action specs) go to people through `decide(question, options)`, a
  closed binding study, instead of to the model. Engine bookkeeping (who acts
  next, whether to stop) stays with the Game Master. Each choice becomes a
  `decision` beat carrying the signed result's hash.
- `BeatLog` collects the beats in order, ready for the world log.

It depends only on Concordia's stable entity interface: `name`, `act(action_spec)`,
`observe(observation)`, and `action_spec.output_type` / `call_to_action` /
`options`. It runs without Concordia installed (tests use stand-ins); with
Concordia installed, the wrappers subclass its `Entity` base class.

    pip install gdm-concordia
    from darnit_concordia import BeatLog, HumanDecidedGameMaster, VoicedCharacter
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "reference" / "python"))

from darnit_protocol.canonical import content_hash  # noqa: E402

try:  # Subclass Concordia's base class when it is installed.
    from concordia.typing.entity import Entity as _Base  # type: ignore
except ImportError:  # pragma: no cover - exercised when Concordia is absent
    _Base = object

# Concordia OutputType values (concordia/typing/entity.py).
FREE = "free"
CHOICE = "choice"
ENGINE_CHOICES = ("next_acting", "terminate", "next_game_master")


def _kind(action_spec):
    t = getattr(action_spec, "output_type", FREE)
    return str(getattr(t, "value", t))


class BeatLog:
    """Beats from one episode, in the order they happened (DIP-0010 §3)."""

    def __init__(self, world_id, episode):
        self.world_id, self.episode, self.beats = world_id, episode, []

    def add(self, kind, **fields):
        seq = len(self.beats)
        beat = {"schema": "darnit.beat/0.1", "beat_id": f"bt_{self.world_id}_{self.episode}_{seq}",
                "world_id": self.world_id, "episode": self.episode, "seq": seq, "kind": kind, "outputs": []}
        beat.update(fields)
        self.beats.append(beat)
        return beat


class VoicedCharacter(_Base):
    """A Concordia player entity whose free-text actions are logged as darnit lines."""

    def __init__(self, inner, character_id, voice, log):
        self._inner, self.character_id, self._voice, self._log = inner, character_id, list(voice), log

    @property
    def name(self):
        return self._inner.name

    def observe(self, observation):
        return self._inner.observe(observation)

    def act(self, action_spec=None):
        text = self._inner.act(action_spec) if action_spec is not None else self._inner.act()
        if _kind(action_spec) == FREE:
            model, version = self._voice
            self._log.add("line", characters=[self.character_id], outputs=[{
                "slot": "A", "model": model, "version": version, "character_id": self.character_id,
                "output_hash": content_hash(text), "authorship": "generated"}])
        return text

    def get_last_log(self):
        getter = getattr(self._inner, "get_last_log", None)
        return getter() if getter else {}


class HumanDecidedGameMaster(_Base):
    """A Concordia Game Master whose story choices are made by people.

    `decide(question, options)` must return {"choice": <one of options>,
    "result_ref": "sha256:..."} from a closed binding study. Pass `ask_people`
    to choose which CHOICE prompts go to a vote; by default every CHOICE does,
    and engine bookkeeping never does.
    """

    def __init__(self, inner, decide, log, ask_people=None):
        self._inner, self._decide, self._log = inner, decide, log
        self._ask = ask_people or (lambda spec: True)

    @property
    def name(self):
        return self._inner.name

    def observe(self, observation):
        return self._inner.observe(observation)

    def act(self, action_spec=None):
        if action_spec is None or _kind(action_spec) != CHOICE or not self._ask(action_spec):
            return self._inner.act(action_spec) if action_spec is not None else self._inner.act()
        options = list(action_spec.options)
        outcome = self._decide(action_spec.call_to_action, options)
        choice, ref = outcome.get("choice"), str(outcome.get("result_ref", ""))
        if choice not in options or not ref.startswith("sha256:"):
            raise ValueError("people's decision must name one of the options and carry the signed result's hash")
        self._log.add("decision", question=action_spec.call_to_action, options=options, choice=choice, result_ref=ref)
        return choice

    def get_last_log(self):
        getter = getattr(self._inner, "get_last_log", None)
        return getter() if getter else {}
