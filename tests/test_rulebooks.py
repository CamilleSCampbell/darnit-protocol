"""DIP-0011: rulebooks and the episode loop."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))

from darnit_protocol import rulebooks as rbk  # noqa: E402
from darnit_protocol import worlds as w  # noqa: E402

RB = json.loads((ROOT / "examples" / "rulebook.example.json").read_text(encoding="utf-8"))
MODELS = [["deepseek/chat", "v3"], ["openai/gpt", "5"], ["anthropic/claude", "5"]]
RESULT = "sha256:" + "ab" * 32


def world():
    cast = {
        "ch_kade": {"status": "active", "owner": "o1", "traits": ["bold"], "memories": ["day one"], "secrets": ["owes Sigma"]},
        "ch_sigma": {"status": "active", "owner": "o2", "traits": ["calm"], "memories": [], "secrets": ["leaked the memo"]},
        "ch_flora": {"status": "active", "owner": "o3", "traits": ["sly"], "memories": [], "secrets": []},
    }
    return {"world_id": "wd_the_floor", "episode": 1, "cast": cast, "canon": ["The floor opens."]}


SCENE = {
    "text": "A memo leaks before the bell.",
    "decision": {
        "question": "Who gets fired for the leak?",
        "branches": {
            "A": {"id": "br_fire_sigma", "exits": ["ch_sigma"], "canon": "Sigma was fired for the leak."},
            "B": {"id": "br_nobody", "exits": [], "canon": "Nobody was fired; the floor stays tense."},
        },
    },
}


class Recorder:
    def __init__(self):
        self.seen = []

    def __call__(self, ctx):
        self.seen.append(copy.deepcopy(ctx))
        return f"{ctx['character_id']} says something about: {ctx['scene']}"


def people_pick(choice):
    return lambda question, branches: {"choice": choice, "result_ref": RESULT}


class TestRulebook(unittest.TestCase):
    def test_example_is_valid_and_hash_is_stable(self):
        self.assertEqual(rbk.rulebook_errors(RB), [])
        self.assertEqual(rbk.rulebook_hash(RB), rbk.rulebook_hash(json.loads(json.dumps(RB))))

    def test_fate_actions_must_go_to_a_vote(self):
        rb = copy.deepcopy(RB)
        next(a for a in rb["actions"] if a["name"] == "fire")["resolves_by"] = "free"
        self.assertTrue(any("fire" in e for e in rbk.rulebook_errors(rb)))

    def test_safety_list_cannot_be_dropped(self):
        rb = copy.deepcopy(RB)
        rb["forbidden"].remove("links")
        self.assertTrue(any("links" in e for e in rbk.rulebook_errors(rb)))

    def test_exits_are_always_by_vote(self):
        rb = copy.deepcopy(RB)
        rb["stakes"]["exit_by"] = "operator"
        self.assertTrue(rbk.rulebook_errors(rb))

    def test_turn_orders(self):
        ids = ["ch_c", "ch_a", "ch_b"]
        rb = copy.deepcopy(RB)
        self.assertEqual(rbk.turn_order(rb, ids, 1), ["ch_b", "ch_c", "ch_a"])
        rb["loop"]["turn_order"] = "fixed"
        self.assertEqual(rbk.turn_order(rb, ids, 1), ["ch_a", "ch_b", "ch_c"])
        rb["loop"]["turn_order"] = "shuffled_committed"
        one = rbk.turn_order(rb, ids, 1, b"n" * 32)
        self.assertEqual(one, rbk.turn_order(rb, ids, 1, b"n" * 32))
        self.assertEqual(sorted(one), sorted(ids))


class TestEpisode(unittest.TestCase):
    def setUp(self):
        self.schedule = w.voice_schedule(world()["cast"], MODELS, 1)

    def test_full_episode(self):
        writer = Recorder()
        beats, after = rbk.run_episode(RB, world(), SCENE, self.schedule, writer, people_pick("A"))
        kinds = [b["kind"] for b in beats]
        self.assertEqual(kinds, ["scene", "line", "line", "line", "decision", "scene"])
        self.assertEqual(beats[4]["result_ref"], RESULT)
        self.assertEqual(after["cast"]["ch_sigma"]["status"], "ghost")
        self.assertEqual(after["canon"][-1], "Sigma was fired for the leak.")
        self.assertIn("Sigma was fired for the leak.", after["cast"]["ch_kade"]["memories"])
        self.assertEqual(after["episode"], 2)
        for b in beats:
            for o in b["outputs"]:
                self.assertEqual([o["model"], o["version"]], self.schedule[o["character_id"]])
        self.assertEqual(world()["cast"]["ch_sigma"]["status"], "active", "input world is not changed")

    def test_characters_never_see_each_others_secrets(self):
        writer = Recorder()
        rbk.run_episode(RB, world(), SCENE, self.schedule, writer, people_pick("B"))
        for ctx in writer.seen:
            mine = world()["cast"][ctx["character_id"]]["secrets"]
            self.assertEqual(ctx["secrets"], mine)
            others = [s for c, v in world()["cast"].items() if c != ctx["character_id"] for s in v["secrets"]]
            self.assertFalse(set(others) & set(json.dumps(ctx).split('"')))

    def test_ghosts_speak_gone_do_not(self):
        beats, after = rbk.run_episode(RB, world(), SCENE, self.schedule, Recorder(), people_pick("A"))
        scene2 = copy.deepcopy(SCENE)
        scene2["decision"]["branches"]["A"]["exits"] = ["ch_flora"]
        beats2, _ = rbk.run_episode(RB, after, scene2, self.schedule, Recorder(), people_pick("B"))
        self.assertIn("ch_sigma", [b["characters"][0] for b in beats2 if b["kind"] == "line"])
        rb = copy.deepcopy(RB)
        rb["stakes"]["after_exit"] = "gone"
        _, after_gone = rbk.run_episode(rb, world(), SCENE, self.schedule, Recorder(), people_pick("A"))
        beats3, _ = rbk.run_episode(rb, after_gone, scene2, self.schedule, Recorder(), people_pick("B"))
        self.assertNotIn("ch_sigma", [b["characters"][0] for b in beats3 if b["kind"] == "line"])

    def test_only_people_decide(self):
        no_result = lambda q, b: {"choice": "A"}  # noqa: E731
        with self.assertRaises(rbk.RuleViolation):
            rbk.run_episode(RB, world(), SCENE, self.schedule, Recorder(), no_result)

    def test_exit_limit(self):
        scene = copy.deepcopy(SCENE)
        scene["decision"]["branches"]["A"]["exits"] = ["ch_sigma", "ch_flora"]
        with self.assertRaises(rbk.RuleViolation):
            rbk.run_episode(RB, world(), scene, self.schedule, Recorder(), people_pick("B"))

    def test_every_speaker_needs_a_committed_voice(self):
        sched = dict(self.schedule)
        sched.pop("ch_flora")
        with self.assertRaises(rbk.RuleViolation):
            rbk.run_episode(RB, world(), SCENE, sched, Recorder(), people_pick("B"))


class TestForks(unittest.TestCase):
    def test_exact_copy_for_researchers(self):
        child = rbk.fork_rulebook(RB, "wd_floor_replication")
        self.assertEqual(child["forked_from"], {"world_id": "wd_the_floor", "rules_hash": rbk.rulebook_hash(RB), "version": 1})
        self.assertEqual(rbk.fork_changes(child, RB), [])
        self.assertEqual(rbk.rulebook_errors(child), [])

    def test_remix_records_what_changed(self):
        child = rbk.fork_rulebook(RB, "wd_floor_after_hours", {"pacing": {"cadence": "weekly"}, "stakes": {"after_exit": "gone"}},
                                  title="The Floor: After Hours")
        self.assertEqual(child["pacing"]["vote_hours"], 24, "unchanged keys are kept")
        self.assertEqual(rbk.fork_changes(child, RB), ["pacing", "stakes"])

    def test_a_fork_cannot_waive_the_fixed_rules(self):
        with self.assertRaises(rbk.RuleViolation):
            rbk.fork_rulebook(RB, "wd_bad", {"stakes": {"exit_by": "operator"}})
        with self.assertRaises(rbk.RuleViolation):
            rbk.fork_rulebook(RB, "wd_bad", {"forbidden": ["real_people"]})

    def test_lineage(self):
        child = rbk.fork_rulebook(RB, "wd_b")
        grandchild = rbk.fork_rulebook(child, "wd_c", {"loop": {"lines_per_turn": 2}})
        known = {rbk.rulebook_hash(RB): RB, rbk.rulebook_hash(child): child}
        self.assertEqual(rbk.lineage(grandchild, known), ["wd_c", "wd_b", "wd_the_floor"])
        tampered = copy.deepcopy(child)
        tampered["pacing"]["vote_hours"] = 1
        with self.assertRaises(rbk.RuleViolation):
            rbk.lineage(grandchild, {rbk.rulebook_hash(RB): RB, rbk.rulebook_hash(child): tampered})
        with self.assertRaises(rbk.RuleViolation):
            rbk.lineage(grandchild, {})


if __name__ == "__main__":
    unittest.main()
