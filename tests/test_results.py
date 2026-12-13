"""DIP-0009: signed results and the human-checked badge."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))

from darnit_protocol import validate_result  # noqa: E402
from darnit_protocol.badge import badge_parts, badge_svg, shields_endpoint  # noqa: E402
from darnit_protocol.results import build_result, result_message, tally, verify_result  # noqa: E402

R = json.loads((ROOT / "test-vectors" / "results.json").read_text(encoding="utf-8"))
APPLY = json.loads((ROOT / "test-vectors" / "apply.json").read_text(encoding="utf-8"))

try:
    import cryptography  # noqa: F401
    HAVE_CRYPTO = True
except ImportError:
    HAVE_CRYPTO = False


class TestResultShape(unittest.TestCase):
    def test_schema(self):
        self.assertEqual(validate_result(R["public_result"]), [])
        self.assertEqual(validate_result(R["private_result"]), [])
        self.assertNotEqual(validate_result(dict(R["public_result"], label="winner")), [])
        self.assertNotEqual(validate_result(dict(R["public_result"], rater_hashes=["hmac:00"])), [])  # no room for reaction-level data

    def test_no_reaction_level_data(self):
        text = json.dumps(R["public_result"])
        for banned in ("hmac:", "rater_hash", "t_ms", "cohort\"", "reading_speed"):
            self.assertNotIn(banned, text)

    def test_tally(self):
        recorded = [c["reaction"] for c in APPLY["cases"] if c["expect"]["outcome"] == "ACCEPT"]
        rows = tally(recorded)
        self.assertEqual(sum(t["picks"] for t in rows), len(recorded))  # every reaction picks exactly one
        self.assertTrue(all(t["shown"] == len(recorded) for t in rows))
        self.assertEqual(rows[0]["picks"], len(recorded))               # the vectors all pick slot A

    def test_small_or_unverified_studies_build_as_private(self):
        recorded = [c["reaction"] for c in APPLY["cases"] if c["expect"]["outcome"] == "ACCEPT"]
        res = build_result(APPLY["study"], recorded, operator_id=R["public_result"]["operator_id"],
                           issued_at="2026-12-11T12:00:00Z", batches=R["public_result"]["batches"])
        self.assertEqual(res["visibility"], "private")
        self.assertEqual(res["raters"]["distinct"], len({r["rater"]["rater_hash"] for r in recorded}))

    def test_message_binds_the_operator(self):
        msg = result_message(R["public_result"])
        self.assertTrue(msg.startswith(b"darnit/result/0.1\x00"))
        other = dict(R["public_result"], operator_id=R["operators"][1]["operator_id"])
        self.assertNotEqual(msg, result_message(other))


class TestBadge(unittest.TestCase):
    def test_text_and_endpoint_match_vectors(self):
        self.assertEqual(badge_parts(R["public_result"]), (R["badge"]["label"], R["badge"]["message"]))
        self.assertEqual(shields_endpoint(R["public_result"]), R["badge"]["shields_endpoint"])
        self.assertEqual(R["badge"]["shields_endpoint"]["schemaVersion"], 1)

    def test_svg(self):
        svg = badge_svg(R["public_result"])
        self.assertEqual(svg, (ROOT / "examples" / "darnit-badge.svg").read_text(encoding="utf-8"))
        self.assertIn("214 verified humans", svg)
        self.assertIn('role="img"', svg)
        self.assertIn("<title>", svg)
        import xml.etree.ElementTree as ET
        ET.fromstring(svg)  # well-formed

    def test_default_label(self):
        res = {k: v for k, v in R["public_result"].items() if k != "label"}
        self.assertEqual(badge_parts(res)[0], "human-checked")

    def test_no_badge_below_the_floor_or_for_tier_zero(self):
        with self.assertRaises(ValueError):
            badge_svg(R["private_result"])
        forced = copy.deepcopy(R["private_result"])
        forced["visibility"] = "public"   # lying about visibility does not help
        with self.assertRaises(ValueError):
            badge_svg(forced)
        tier0 = copy.deepcopy(R["public_result"])
        tier0["raters"]["min_tier"] = 0
        with self.assertRaises(ValueError):
            shields_endpoint(tier0)

    def test_badge_never_names_a_winner(self):
        text = " ".join(badge_parts(R["public_result"])).lower()
        for word in ("win", "best", "funniest", "#1", "provider"):
            self.assertNotIn(word, text)


@unittest.skipUnless(HAVE_CRYPTO, "needs the optional cryptography package")
class TestVerifyResult(unittest.TestCase):
    """Against hand-written expected reasons (DIP-0009 §3)."""

    def test_cases(self):
        records = {r["operator_id"]: r for r in R["operators"]}
        for c in R["cases"]:
            with self.subTest(c["name"]):
                head = c.get("head") or (R["head"] if c.get("with_head") else None)
                self.assertEqual(verify_result(c["result"], records[c["operator"]], head)[1], c["expect"], c.get("note", ""))

    def test_every_signed_field_is_covered(self):
        record = R["operators"][0]
        for path in (["question"], ["study_id"], ["commitment"], ["issued_at"], ["raters", "distinct"],
                     ["reactions", "accepted"], ["batches", "head_hex"], ["label"]):
            changed = copy.deepcopy(R["public_result"])
            target = changed
            for k in path[:-1]:
                target = target[k]
            v = target[path[-1]]
            # (distinct goes down, not up: more raters than reactions is caught earlier as INCONSISTENT)
            target[path[-1]] = (v - 1 if path == ["raters", "distinct"] else v + 1 if isinstance(v, int) else "2026-12-11T12:00:01Z" if path == ["issued_at"]
                                else "human-checked" if path == ["label"] else v[:-1] + ("0" if v[-1] != "0" else "1"))
            with self.subTest(".".join(path)):
                self.assertEqual(verify_result(changed, record)[1], "BAD_SIGNATURE")

    def test_cli_verify_and_make(self):
        ex = ROOT / "examples"
        args = [str(ex / "result.example.json"), str(ex / "operator.example.json"), "--head", str(ex / "head.example.json")]
        with tempfile.TemporaryDirectory() as d:
            ok = subprocess.run([sys.executable, str(ROOT / "tools" / "badge.py"), "make", *args, "--out", d], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("VALID", ok.stdout)
            self.assertEqual((Path(d) / "darnit-badge.svg").read_text(encoding="utf-8"), (ex / "darnit-badge.svg").read_text(encoding="utf-8"))
            bad = Path(d) / "tampered.json"
            tampered = json.loads((ex / "result.example.json").read_text(encoding="utf-8"))
            tampered["raters"]["distinct"] = 9999
            tampered["reactions"]["accepted"] = 9999
            bad.write_text(json.dumps(tampered), encoding="utf-8")
            no = subprocess.run([sys.executable, str(ROOT / "tools" / "badge.py"), "verify", str(bad), str(ex / "operator.example.json")], capture_output=True, text=True)
            self.assertEqual(no.returncode, 1)
            self.assertIn("NOT VALID: BAD_SIGNATURE", no.stdout)


if __name__ == "__main__":
    unittest.main()
