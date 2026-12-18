"""DIP-0012 languages."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))

from darnit_protocol import content_hash, validate_reaction  # noqa: E402
from darnit_protocol import languages as L  # noqa: E402

EXAMPLE = json.loads((ROOT / "examples" / "reaction.example.json").read_text(encoding="utf-8"))


def rater(n):
    return "hmac:" + f"{n:064x}"


def pair(n, a, b, lang, pick, rater_n=None, rater_lang=None, made_as="native", extra=()):
    """A pairwise round between models a and b in `lang`."""
    return {
        "study_id": "rq12",
        "task": {"type": "pairwise", "prompt_id": f"p_{n}"},
        "outputs": [
            {"slot": "A", "model": a, "version": "v1", "output_hash": content_hash(f"a{n}"), "lang": lang, "made_as": made_as},
            {"slot": "B", "model": b, "version": "v1", "output_hash": content_hash(f"b{n}"), "lang": lang, "made_as": made_as},
        ],
        "signals": [{"type": "choice", "value": pick}, *extra],
        "rater": {"rater_hash": rater(rater_n if rater_n is not None else n), "kind": "human",
                  "verification_tier": 2, "cohort": [f"lang:{rater_lang or lang}"]},
    }


class Matching(unittest.TestCase):
    def test_native_speaker_matches(self):
        self.assertTrue(L.language_matched(pair(1, "gemini", "grok", "uk", "A")))

    def test_outsider_does_not_match(self):
        self.assertFalse(L.language_matched(pair(1, "gemini", "grok", "fa", "A", rater_lang="es")))

    def test_study_language_is_the_default(self):
        r = pair(1, "gemini", "grok", "es", "A")
        for o in r["outputs"]:
            del o["lang"]
        self.assertEqual(L.output_langs(r, {"attributes": {"lang": "es"}}), ["es", "es"])
        self.assertTrue(L.language_matched(r, {"attributes": {"lang": "es"}}))

    def test_no_language_passes(self):
        r = pair(1, "gemini", "grok", "en", "A")
        for o in r["outputs"]:
            del o["lang"], o["made_as"]
        self.assertTrue(L.language_matched(r))


class Fields(unittest.TestCase):
    def test_schema_accepts_lang_and_made_as(self):
        r = copy.deepcopy(EXAMPLE)
        for o in r["outputs"]:
            o["lang"], o["made_as"] = "fa", "native"
        self.assertEqual(validate_reaction(r), [])

    def test_schema_rejects_bad_values(self):
        r = copy.deepcopy(EXAMPLE)
        r["outputs"][0]["lang"] = "Persian"
        r["outputs"][1]["made_as"] = "vibes"
        self.assertEqual(len(validate_reaction(r)), 2)

    def test_lang_and_made_as_go_together(self):
        r = pair(1, "gemini", "grok", "uk", "A")
        del r["outputs"][0]["made_as"]
        del r["outputs"][1]["lang"]
        errs = L.output_errors(r)
        self.assertEqual(len(errs), 2)
        self.assertEqual(L.output_errors(pair(2, "gemini", "grok", "uk", "A")), [])


class Gap(unittest.TestCase):
    def setUp(self):
        rs = []
        n = 0
        # English: grok wins 6 of 10. Ukrainian and Persian: grok wins 3 of 10 each.
        for lang, grok_wins in (("en", 6), ("uk", 3), ("fa", 3)):
            for i in range(10):
                n += 1
                rs.append(pair(n, "grok", "claude", lang, "A" if i < grok_wins else "B"))
        n += 1
        rs.append(pair(n, "grok", "claude", "uk", None))                    # a "meh": no game
        n += 1
        rs.append(pair(n, "grok", "claude", "uk", "A", rater_lang="en"))    # outsider: left out
        self.rs = rs

    def test_shares(self):
        s = L.win_shares_by_lang(self.rs)
        self.assertEqual(s["grok"]["en"]["games"], 10)
        self.assertAlmostEqual(s["grok"]["uk"]["share"], 0.3)
        self.assertAlmostEqual(s["claude"]["fa"]["share"], 0.7)

    def test_gap(self):
        g = L.language_gap(self.rs, base="en")
        self.assertAlmostEqual(g["grok"]["gap"], 0.6 - 0.3)
        self.assertAlmostEqual(g["claude"]["gap"], 0.4 - 0.7)

    def test_outsiders_count_when_asked(self):
        s = L.win_shares_by_lang(self.rs, matched_only=False)
        self.assertEqual(s["grok"]["uk"]["games"], 11)


class Confound(unittest.TestCase):
    def test_same_rater_both(self):
        rs = [
            pair(1, "gemini", "grok", "uk", "A", rater_n=7, extra=[{"type": "fluency", "slot": "A", "value": 5}]),
            pair(2, "gemini", "grok", "uk", "B", rater_n=8),
        ]
        self.assertEqual(L.fluency_confounded(rs), {"rq12": 1})

    def test_separate_raters_clean(self):
        fluency_only = pair(1, "gemini", "grok", "uk", "A", rater_n=7)
        fluency_only["signals"] = [{"type": "fluency", "slot": "A", "value": 4}]
        rs = [fluency_only, pair(2, "gemini", "grok", "uk", "B", rater_n=8)]
        self.assertEqual(L.fluency_confounded(rs), {})


class Floors(unittest.TestCase):
    def test_pilot_is_not_public(self):
        rs = [pair(i, "gemini", "grok", "fa", "A") for i in range(12)]
        self.assertEqual(L.language_floors(rs), {"fa": {"raters": 12, "public": False}})

    def test_hundred_matched_raters_is_public(self):
        rs = [pair(i, "gemini", "grok", "uk", "A") for i in range(100)]
        rs.append(pair(500, "gemini", "grok", "uk", "A", rater_lang="es"))   # doesn't count
        self.assertEqual(L.language_floors(rs)["uk"], {"raters": 100, "public": True})


class Travels(unittest.TestCase):
    def test_lowest_group_wins(self):
        rs = []
        n = 0
        for lang, wins in (("es", 3), ("uk", 2)):
            for i in range(4):
                n += 1
                rs.append(pair(n, "gemini", "grok", lang, "A" if i < wins else "B"))
        t = L.travels(rs, min_raters=4)
        self.assertAlmostEqual(t["gemini"]["bridge"], 0.5)
        self.assertEqual(set(t["gemini"]["groups"]), {"lang:es", "lang:uk"})


class CanonAcrossLanguages(unittest.TestCase):
    """DIP-0012 §6: one language's fans can't make canon alone (worlds.canon_status with lang: groups)."""

    def setUp(self):
        from darnit_protocol import worlds
        self.canon = worlds.canon_status

    def votes(self, picks_by_lang):
        rs, n = [], 0
        for lang, picks in picks_by_lang.items():
            for p in picks:
                n += 1
                rs.append(pair(n, "x", "y", lang, p))
        return rs

    def test_agreement_across_languages_is_canon(self):
        rs = self.votes({"uk": ["A"] * 4 + ["B"], "fa": ["A"] * 3 + ["B"] * 2})
        out = self.canon(rs, {"A": "betray", "B": "forgive"}, faction_prefix="lang:", min_raters=5)
        self.assertEqual((out["branch"], out["status"]), ("betray", "canon"))

    def test_one_language_alone_is_only_a_fan_favorite(self):
        rs = self.votes({"en": ["A"] * 9, "uk": ["B"] * 5})
        out = self.canon(rs, {"A": "betray", "B": "forgive"}, faction_prefix="lang:", min_raters=5)
        self.assertEqual((out["branch"], out["status"]), ("betray", "fan_favorite"))


if __name__ == "__main__":
    unittest.main()
