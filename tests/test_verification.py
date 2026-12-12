"""DIP-0008: verification methods, rater pseudonyms, cohort codes and the outside adapters."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))

from darnit_protocol import LedgerState, apply, validate_reaction, validate_study  # noqa: E402
from darnit_protocol import verification as ver  # noqa: E402

V = json.loads((ROOT / "test-vectors" / "verification.json").read_text(encoding="utf-8"))
KEY = bytes.fromhex(V["rater_key_hex"])


class TestMethods(unittest.TestCase):
    def test_rater_hashes_match_vectors(self):
        for row in V["rater_hashes"]:
            self.assertEqual(ver.rater_hash_for(KEY, row["method"], row["subject"]), row["rater_hash"])

    def test_same_person_same_pseudonym_other_method_differs(self):
        a = ver.rater_hash_for(KEY, "cohort_code", "mkt-420#0")
        self.assertEqual(a, ver.rater_hash_for(KEY, "cohort_code", "mkt-420#0"))
        self.assertNotEqual(a, ver.rater_hash_for(KEY, "sms", "mkt-420#0"))
        self.assertNotEqual(a, ver.rater_hash_for(bytes(32), "cohort_code", "mkt-420#0"))  # another operator's key
        # A method name can never contain the 0x00 separator, so (method, subject) pairs cannot blur together.
        with self.assertRaises(ValueError):
            ver.rater_hash_for(KEY, "sms\x00x", "y")

    def test_method_tiers(self):
        self.assertEqual({m: ver.tier_for(m) for m in V["method_tiers"]}, V["method_tiers"])
        for bad in ("telepathy", "Personhood:World", "", "sms:"):
            with self.assertRaises(ValueError):
                ver.tier_for(bad)

    def test_rater_object_is_schema_valid(self):
        verified = ver.verify_cohort_code(KEY, "mkt-420", V["cohort_codes"]["codes"][0])
        rater = ver.rater_for(verified, KEY, cohort=["class:mkt-420"])
        self.assertEqual((rater["verification_tier"], rater["method"], rater["kind"]), (3, "cohort_code", "human"))
        self.assertNotIn("mkt-420#0", json.dumps(rater))  # the subject never appears in a reaction
        r = copy.deepcopy(V["cases"][0]["reaction"])
        r["rater"] = rater
        self.assertEqual(validate_reaction(r), [])
        r["rater"]["method"] = "Not A Method"
        self.assertNotEqual(validate_reaction(r), [])


class TestCohortCodes(unittest.TestCase):
    def test_codes_match_vectors_and_verify(self):
        codes = ver.cohort_codes(KEY, "mkt-420", 3)
        self.assertEqual(codes, V["cohort_codes"]["codes"])
        self.assertEqual(len(set(codes)), 3)
        for i, code in enumerate(codes):
            got = ver.verify_cohort_code(KEY, "mkt-420", code)
            self.assertEqual((got.subject, got.tier, got.method), (f"mkt-420#{i}", 3, "cohort_code"))

    def test_typed_by_hand(self):
        code = ver.cohort_code(KEY, "mkt-420", 7)
        sloppy = " " + code.lower().replace("-", " ").replace("0", "o") + " "
        self.assertEqual(ver.verify_cohort_code(KEY, "mkt-420", sloppy).subject, "mkt-420#7")

    def test_rejections(self):
        code = ver.cohort_code(KEY, "mkt-420", 1)
        def reason(*a, **k):
            with self.assertRaises(ver.VerificationError) as cm:
                ver.verify_cohort_code(*a, **k)
            return cm.exception.code
        self.assertEqual(reason(KEY, "other-class", code), "BAD_CODE")           # a code from another group
        self.assertEqual(reason(bytes(32), "mkt-420", code), "BAD_CODE")         # another operator's key
        flipped = code[:-1] + ("0" if code[-1] != "0" else "1")
        self.assertEqual(reason(KEY, "mkt-420", flipped), "BAD_CODE")
        self.assertEqual(reason(KEY, "mkt-420", "nope"), "BAD_CODE_FORMAT")
        self.assertEqual(reason(KEY, "mkt-420", ver.cohort_code(KEY, "mkt-420", 40), issued=40), "CODE_NOT_ISSUED")

    def test_guessing_is_hopeless(self):
        hits = 0
        for i in range(2000):
            try:
                ver.verify_cohort_code(KEY, "mkt-420", ver._b32encode(i.to_bytes(8, "big")))
                hits += 1
            except ver.VerificationError:
                pass
        self.assertEqual(hits, 0)


class TestApplyWithMethods(unittest.TestCase):
    """SPEC §4 rows 10 and 10a against hand-written expectations."""

    def test_cases(self):
        self.assertEqual(validate_study(V["study"]), [])
        state = LedgerState(studies={V["study"]["study_id"]: V["study"]})
        for case in V["cases"]:
            with self.subTest(case["name"]):
                outcome, reason, state = apply(state, case["reaction"])
                self.assertEqual((outcome, reason), (case["expect"]["outcome"], case["expect"]["reason"]), case["note"])
        self.assertEqual(len(state.scored()), 2)
        self.assertEqual(len(state.quarantine), 3)

    def test_study_without_list_accepts_any_method(self):
        study = {k: v for k, v in V["study"].items() if k != "accepted_methods"}
        state = LedgerState(studies={study["study_id"]: study})
        sms = next(c["reaction"] for c in V["cases"] if c["name"] == "quarantine_method_not_listed")
        self.assertEqual(apply(state, sms)[:2], ("ACCEPT", "OK"))


class FakeHttp:
    """Stands in for the provider's API. Records the request and returns a canned reply."""
    def __init__(self, status, body):
        self.status, self.body, self.calls = status, body, []

    def __call__(self, method, url, headers=None, body=None, timeout=15):
        self.calls.append({"method": method, "url": url, "headers": headers or {}, "body": body})
        return self.status, self.body


class TestWorldIdAdapter(unittest.TestCase):
    """Request and response shapes follow docs.world.org/world-id/reference/api (verify v4). Not a live test."""
    PROOF = {"protocol_version": "4.0", "nonce": "0x01", "action": "darnit-rater",
             "responses": [{"identifier": "orb", "issuer_schema_id": 1, "nullifier": "0xABC", "proof": ["0x1"] * 5, "signal_hash": "0x0", "expires_at_min": 1}]}

    def verifier(self, status, body, **kw):
        http = FakeHttp(status, body)
        return ver.WorldIdVerifier("rp_test", "darnit-rater", http=http, **kw), http

    def test_success_forwards_the_proof_unchanged(self):
        v, http = self.verifier(200, {"success": True, "nullifier": "0xABC", "results": [{"identifier": "orb", "success": True, "nullifier": "0xABC"}]})
        got = v.verify(self.PROOF)
        self.assertEqual((got.method, got.subject, got.tier), ("personhood:world-id", "0xabc", 1))
        self.assertEqual(got.detail, {"credentials": ["orb"]})
        self.assertEqual(http.calls[0]["url"], "https://developer.world.org/api/v4/verify/rp_test")
        self.assertEqual(http.calls[0]["body"], self.PROOF)
        self.assertEqual(ver.rater_for(got, KEY)["rater_hash"], ver.rater_hash_for(KEY, "personhood:world-id", "0xabc"))

    def test_nullifier_from_results_when_not_top_level(self):
        v, _ = self.verifier(200, {"success": True, "results": [{"identifier": "document", "success": False}, {"identifier": "orb", "success": True, "nullifier": "0xDEF"}]})
        self.assertEqual(v.verify(self.PROOF).subject, "0xdef")

    def test_failures(self):
        def code(verifier, proof=None):
            with self.assertRaises(ver.VerificationError) as cm:
                verifier.verify(self.PROOF if proof is None else proof)
            return cm.exception.code
        self.assertEqual(code(self.verifier(400, {"success": False, "code": "all_verifications_failed", "detail": "x"})[0]), "all_verifications_failed")
        self.assertEqual(code(self.verifier(500, {})[0]), "http_500")
        self.assertEqual(code(self.verifier(200, {"success": True, "results": []})[0]), "NO_NULLIFIER")
        self.assertEqual(code(self.verifier(200, {"success": True, "nullifier": "0x1", "environment": "staging"})[0]), "NOT_PRODUCTION")
        v, http = self.verifier(200, {"success": True, "nullifier": "0x1"})
        self.assertEqual(code(v, dict(self.PROOF, action="some-other-action")), "ACTION_MISMATCH")
        self.assertEqual(code(v, {"action": "darnit-rater"}), "MALFORMED_PROOF")
        self.assertEqual(http.calls, [])  # nothing was sent for proofs rejected locally


class TestHumanPassportAdapter(unittest.TestCase):
    """Shapes follow docs.passport.xyz Stamps API v2. Not a live test."""
    ADDR = "0x" + "Ab" * 20

    def test_passing_score(self):
        http = FakeHttp(200, {"address": self.ADDR, "score": "25.5", "passing_score": True})
        got = ver.HumanPassportVerifier("42", "key-123", http=http).verify(self.ADDR, address_authenticated=True)
        self.assertEqual((got.method, got.subject, got.tier), ("personhood:human-passport", self.ADDR.lower(), 1))
        self.assertEqual(http.calls[0]["url"], f"https://api.passport.xyz/v2/stamps/42/score/{self.ADDR}")
        self.assertEqual(http.calls[0]["headers"], {"X-API-KEY": "key-123"})

    def test_failures(self):
        def code(http, addr=None, auth=True):
            with self.assertRaises(ver.VerificationError) as cm:
                ver.HumanPassportVerifier("42", "k", http=http).verify(addr or self.ADDR, address_authenticated=auth)
            return cm.exception.code
        self.assertEqual(code(FakeHttp(200, {"score": "3.0", "passing_score": False})), "SCORE_BELOW_THRESHOLD")
        self.assertEqual(code(FakeHttp(401, {"detail": "bad key"})), "http_401")
        untouched = FakeHttp(200, {"passing_score": True})
        self.assertEqual(code(untouched, auth=False), "ADDRESS_NOT_AUTHENTICATED")
        self.assertEqual(code(untouched, addr="vitalik.eth"), "BAD_ADDRESS")
        self.assertEqual(untouched.calls, [])


if __name__ == "__main__":
    unittest.main()
