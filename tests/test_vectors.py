"""Run the reference implementation against the test vectors.

    python3 -m unittest discover -s tests
"""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))

from darnit_protocol import (  # noqa: E402
    ZERO_HEAD, LedgerState, apply, canonical, chain_head, inclusion_proof, merkle_root,
    validate_reaction, validate_study, verify_commitment, verify_inclusion,
)
from darnit_protocol.ledger import batch_order  # noqa: E402

APPLY = json.loads((ROOT / "test-vectors" / "apply.json").read_text(encoding="utf-8"))
DIPS = json.loads((ROOT / "test-vectors" / "apply_dips.json").read_text(encoding="utf-8"))
LEDGER = json.loads((ROOT / "test-vectors" / "ledger.json").read_text(encoding="utf-8"))


class TestSchemas(unittest.TestCase):
    def test_example_study_is_valid(self):
        self.assertEqual(validate_study(APPLY["study"]), [])

    def test_example_reaction_is_valid(self):
        self.assertEqual(validate_reaction(APPLY["cases"][0]["reaction"]), [])

    def test_energy_fields_optional_and_checked(self):
        r = copy.deepcopy(APPLY["cases"][0]["reaction"])
        r["outputs"][0].update({"tokens_out": 42, "energy_wh": 0.24, "energy_basis": "disclosed"})
        self.assertEqual(validate_reaction(r), [])
        r["outputs"][0]["energy_basis"] = "guessed"
        self.assertNotEqual(validate_reaction(r), [])
        s = dict(APPLY["study"], compute={"max_outputs": 40, "reuse_outputs": True})
        self.assertEqual(validate_study(s), [])


class TestApply(unittest.TestCase):
    def test_cases_in_order(self):
        state = LedgerState(studies={APPLY["study"]["study_id"]: APPLY["study"]})
        for c in APPLY["cases"]:
            with self.subTest(c["name"]):
                outcome, reason, state = apply(state, c["reaction"])
                self.assertEqual((outcome, reason), (c["expect"]["outcome"], c["expect"]["reason"]), c["note"])

    def test_dip_cases(self):
        self.assertEqual(validate_study(DIPS["study"]), [])
        state = LedgerState(studies={DIPS["study"]["study_id"]: DIPS["study"]})
        for c in DIPS["cases"]:
            with self.subTest(c["name"]):
                outcome, reason, state = apply(state, c["reaction"])
                self.assertEqual((outcome, reason), (c["expect"]["outcome"], c["expect"]["reason"]), c["note"])

    def test_apply_does_not_mutate_input_state(self):
        state = LedgerState(studies={APPLY["study"]["study_id"]: APPLY["study"]})
        before = copy.deepcopy(state)
        apply(state, APPLY["cases"][0]["reaction"])
        self.assertEqual(state, before)

    def test_flagged_reactions_are_recorded_but_not_scored(self):
        state = LedgerState(studies={APPLY["study"]["study_id"]: APPLY["study"]})
        for c in APPLY["cases"]:
            _, _, state = apply(state, c["reaction"])
        scored = {r["reaction_id"] for r in state.scored()}
        recorded = {r["reaction_id"] for r in state.recorded}
        self.assertTrue(scored < recorded)
        self.assertEqual(len(state.quarantine), 1)


class TestLedger(unittest.TestCase):
    def recorded(self):
        return [c["reaction"] for c in APPLY["cases"] if c["expect"]["outcome"] in ("ACCEPT", "FLAG")]

    def test_batch_order(self):
        ids = [r["reaction_id"] for r in batch_order(self.recorded())]
        self.assertEqual(ids, LEDGER["reaction_ids_in_batch_order"])

    def test_merkle_root(self):
        self.assertEqual(merkle_root(self.recorded()).hex(), LEDGER["merkle_root_hex"])
        self.assertEqual(merkle_root([]).hex(), LEDGER["empty_batch_root_hex"])

    def test_chain_head(self):
        root = bytes.fromhex(LEDGER["merkle_root_hex"])
        head = chain_head(bytes.fromhex(LEDGER["prev_head_hex"]), root, LEDGER["batch_k"], LEDGER["t_k"])
        self.assertEqual(head.hex(), LEDGER["head_hex"])
        self.assertEqual(bytes.fromhex(LEDGER["prev_head_hex"]), ZERO_HEAD)

    def test_inclusion_proofs_every_leaf_and_size(self):
        base = batch_order(self.recorded())
        for size in range(1, len(base) + 1):
            batch = base[:size]
            root = merkle_root(batch)
            for i, r in enumerate(batch):
                with self.subTest(size=size, index=i):
                    proof = inclusion_proof(batch, i)
                    self.assertTrue(verify_inclusion(r, i, size, proof, root))
                    if size > 1:
                        other = batch[(i + 1) % size]
                        self.assertFalse(verify_inclusion(other, i, size, proof, root))

    def test_tampering_changes_root(self):
        batch = self.recorded()
        tampered = copy.deepcopy(batch)
        tampered[0]["signals"][-1]["value"] = "B"
        self.assertNotEqual(merkle_root(batch), merkle_root(tampered))


class TestCanonicalAndCommitment(unittest.TestCase):
    def test_canonical(self):
        ex = LEDGER["canonical_example"]
        self.assertEqual(canonical(ex["input"]).decode("utf-8"), ex["canonical_utf8"])

    def test_commitment(self):
        c = LEDGER["commitment"]
        self.assertTrue(verify_commitment(c["commitment"], c["spec"], bytes.fromhex(c["nonce_hex"])))
        changed = dict(c["spec"], scoring_code="something-else")
        self.assertFalse(verify_commitment(c["commitment"], changed, bytes.fromhex(c["nonce_hex"])))


class TestInterop(unittest.TestCase):
    def test_bridging_score_takes_worst_group(self):
        from darnit_protocol.interop import bridging_scores
        base = APPLY["cases"][0]["reaction"]
        rs = []
        # Group en: model-x (slot A) wins 70%; group es: model-x wins 40%. 200 raters each.
        for g, a_wins in (("lang:en", 140), ("lang:es", 80)):
            for i in range(200):
                r = copy.deepcopy(base)
                r["rater"]["rater_hash"] = "hmac:" + f"{g}{i}".encode().hex()[:32].ljust(32, "0")
                r["rater"]["cohort"] = [g]
                r["signals"][-1]["value"] = "A" if i < a_wins else "B"
                rs.append(r)
        s = bridging_scores(rs, group_prefix="lang:")
        self.assertAlmostEqual(s["provider-a/model-x"]["bridge"], 0.40)
        self.assertAlmostEqual(s["provider-b/model-y"]["bridge"], 0.30)
        self.assertEqual(bridging_scores(rs[:300], group_prefix="lang:").keys(), {"provider-a/model-x", "provider-b/model-y"})
        self.assertEqual(bridging_scores(rs[:100], group_prefix="lang:"), {})

    def test_attestation_has_no_personal_fields(self):
        from darnit_protocol.interop import to_attestation
        a = to_attestation(APPLY["cases"][0]["reaction"])
        self.assertNotIn("rater_hash", json.dumps(a))
        self.assertNotIn("cohort", a)
        self.assertEqual(a["decision"], "A")
        self.assertTrue(a["leaf_hash"].startswith("sha256:"))


if __name__ == "__main__":
    unittest.main()
