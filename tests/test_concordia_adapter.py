"""integrations/concordia: people decide a Concordia simulation's story choices."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrations" / "concordia"))

import darnit_concordia as dc  # noqa: E402

RESULT = "sha256:" + "cd" * 32


def spec(kind, call="What happens next?", options=()):
    try:  # Use Concordia's real ActionSpec when it is installed.
        from concordia.typing import entity as ce
        return ce.ActionSpec(call_to_action=call, output_type=ce.OutputType(kind), options=tuple(options))
    except ImportError:
        return SimpleNamespace(call_to_action=call, output_type=kind, options=tuple(options))


class FakeAgent:
    def __init__(self, name, line):
        self.name, self.line, self.seen = name, line, []

    def observe(self, observation):
        self.seen.append(observation)

    def act(self, action_spec=None):
        return self.line


class FakeGM(FakeAgent):
    def act(self, action_spec=None):
        return action_spec.options[0] if action_spec is not None and action_spec.options else "narration"


class TestAdapter(unittest.TestCase):
    def setUp(self):
        self.log = dc.BeatLog("wd_the_floor", 3)

    def test_free_actions_become_voiced_lines(self):
        kade = dc.VoicedCharacter(FakeAgent("Kade", "Sigma leaked the memo."), "ch_kade", ["deepseek/chat", "v3"], self.log)
        kade.observe("The bell rings.")
        self.assertEqual(kade.act(spec("free")), "Sigma leaked the memo.")
        kade.act(spec("choice", options=("yes", "no")))
        self.assertEqual(len(self.log.beats), 1, "only free text is a line")
        out = self.log.beats[0]["outputs"][0]
        self.assertEqual((out["character_id"], out["model"], out["authorship"]), ("ch_kade", "deepseek/chat", "generated"))
        self.assertEqual(kade.name, "Kade")
        self.assertEqual(kade._inner.seen, ["The bell rings."])

    def test_people_make_story_choices(self):
        asked = []

        def people(question, options):
            asked.append((question, options))
            return {"choice": "Fire Sigma", "result_ref": RESULT}

        gm = dc.HumanDecidedGameMaster(FakeGM("Narrator", ""), people, self.log)
        pick = gm.act(spec("choice", "Who gets fired?", ("Keep everyone", "Fire Sigma")))
        self.assertEqual(pick, "Fire Sigma", "the model's own pick would have been the first option")
        self.assertEqual(asked, [("Who gets fired?", ["Keep everyone", "Fire Sigma"])])
        self.assertEqual(self.log.beats[-1]["kind"], "decision")
        self.assertEqual(self.log.beats[-1]["result_ref"], RESULT)

    def test_engine_bookkeeping_stays_with_the_game_master(self):
        gm = dc.HumanDecidedGameMaster(FakeGM("Narrator", ""), lambda q, o: self.fail("people asked"), self.log)
        self.assertEqual(gm.act(spec("next_acting", "Who acts next?", ("Kade", "Sigma"))), "Kade")
        self.assertEqual(gm.act(spec("free", "Describe the room.")), "narration")
        self.assertEqual(self.log.beats, [])

    def test_no_signed_result_no_decision(self):
        gm = dc.HumanDecidedGameMaster(FakeGM("Narrator", ""), lambda q, o: {"choice": o[1]}, self.log)
        with self.assertRaises(ValueError):
            gm.act(spec("choice", "Who gets fired?", ("Keep everyone", "Fire Sigma")))

    def test_only_selected_choices_go_to_a_vote(self):
        gm = dc.HumanDecidedGameMaster(FakeGM("Narrator", ""), lambda q, o: self.fail("people asked"), self.log,
                                       ask_people=lambda s: s.call_to_action.startswith("VOTE:"))
        self.assertEqual(gm.act(spec("choice", "Weather?", ("rain", "sun"))), "rain")


if __name__ == "__main__":
    unittest.main()
