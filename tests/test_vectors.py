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



OTEL = json.loads((ROOT / "test-vectors" / "otel.json").read_text(encoding="utf-8"))
OPS = json.loads((ROOT / "test-vectors" / "operators.json").read_text(encoding="utf-8"))

try:
    import cryptography  # noqa: F401
    HAVE_CRYPTO = True
except ImportError:
    HAVE_CRYPTO = False


class TestOpenTelemetry(unittest.TestCase):
    """DIP-0006."""

    def reaction(self, rid):
        return next(c["reaction"] for c in APPLY["cases"] if c["reaction"]["reaction_id"] == rid)

    def test_export_matches_vectors(self):
        from darnit_protocol.otel import to_otel_events
        for case in OTEL["export"]:
            with self.subTest(case["reaction_id"]):
                got = to_otel_events(self.reaction(case["reaction_id"]), case["outcome"], operator_id=case["operator_id"])
                self.assertEqual(got, case["events"])

    def test_export_shape(self):
        from darnit_protocol.otel import to_otel_events
        events = OTEL["export"][0]["events"]
        self.assertEqual(len(events), 2)
        for e in events:
            self.assertEqual(e["name"], "gen_ai.evaluation.result")
            self.assertIn("gen_ai.evaluation.name", e["attributes"])  # required by OpenTelemetry
        self.assertEqual(sorted(e["attributes"]["gen_ai.evaluation.score.value"] for e in events), [0.0, 1.0])
        flagged = OTEL["export"][1]["events"]
        self.assertTrue(all(e["attributes"]["darnit.scored"] is False for e in flagged))
        with self.assertRaises(ValueError):
            to_otel_events(self.reaction(OTEL["export"][0]["reaction_id"]), "QUARANTINE")

    def test_export_has_no_personal_fields(self):
        text = json.dumps(OTEL["export"])
        for banned in ("rater_hash", "hmac:", "cohort", "t_ms", "reading_speed"):
            self.assertNotIn(banned, text)

    def test_import_builds_a_valid_binary_reaction(self):
        from darnit_protocol.otel import reaction_from_feedback
        r = OTEL["import"]["reaction"]
        self.assertEqual(validate_reaction(r), [])
        self.assertEqual(r["task"]["type"], "binary")
        self.assertIs(r["signals"][0]["value"], True)
        bad = copy.deepcopy(OTEL["import"]["event"])
        bad["attributes"]["gen_ai.response.id"] = "chatcmpl-123"
        with self.assertRaises(ValueError):
            reaction_from_feedback(bad, reaction_id="x", study_id="s", prompt_id="p", prompt_hash=r["task"]["prompt_hash"],
                                   model="m", version="v", rater=r["rater"], consent=r["consent"],
                                   created_at=r["created_at"], t_ms=1)

    def test_imported_feedback_still_goes_through_apply(self):
        """An unverified in-app rater cannot reach public scores (QUARANTINE)."""
        r = copy.deepcopy(OTEL["import"]["reaction"])
        r["rater"]["verification_tier"] = 0
        study = dict(copy.deepcopy(APPLY["study"]), study_id=r["study_id"], task_type="binary", blind=False)
        outcome, reason, _ = apply(LedgerState(studies={study["study_id"]: study}), r)
        self.assertEqual((outcome, reason), ("QUARANTINE", "TIER_BELOW_MINIMUM"))
        r["rater"]["kind"] = "agent"
        outcome, reason, _ = apply(LedgerState(studies={study["study_id"]: study}), r)
        self.assertEqual((outcome, reason), ("REJECT", "AGENT_CANNOT_REACT"))


class TestOperatorSchemas(unittest.TestCase):
    """DIP-0007 objects validate against their schemas (no crypto needed)."""

    def test_records_and_heads_are_schema_valid(self):
        from darnit_protocol import validate_head, validate_operator
        for rec in OPS["operators"]:
            self.assertEqual(validate_operator(rec), [], rec["name"])
        for h in OPS["chain"]["heads"]:
            self.assertEqual(validate_head(h), [])

    def test_study_may_name_its_operator(self):
        s = dict(APPLY["study"], operator_id=OPS["operators"][0]["operator_id"])
        self.assertEqual(validate_study(s), [])
        self.assertNotEqual(validate_study(dict(s, operator_id="darnit")), [])

    def test_head_message_bytes(self):
        from darnit_protocol.operators import head_message
        ex = OPS["head_message_example"]
        msg = head_message(ex["operator_id"], bytes.fromhex(ex["head_hex"]), ex["k"], ex["t_k"], ex["n_k"])
        self.assertEqual(msg.hex(), ex["message_hex"])
        self.assertTrue(msg.startswith(b"darnit/head/0.1\x00"))

    def test_chain_links(self):
        from darnit_protocol.operators import verify_chain
        heads = OPS["chain"]["heads"]
        self.assertEqual(verify_chain(heads), (True, "OK"))
        self.assertEqual(verify_chain(heads[1:]), (False, "GAP"))
        broken = [heads[0], dict(heads[1], prev_head_hex="00" * 32)]
        self.assertEqual(verify_chain(broken), (False, "BROKEN_LINK"))


@unittest.skipUnless(HAVE_CRYPTO, "needs the optional cryptography package")
class TestOperatorSignatures(unittest.TestCase):
    """DIP-0007 signature checks against hand-written expected reasons."""

    def records(self):
        return {r["operator_id"]: r for r in OPS["operators"]}

    def test_record_cases(self):
        from darnit_protocol.operators import verify_operator_record
        for c in OPS["record_cases"]:
            with self.subTest(c["name"]):
                self.assertEqual(verify_operator_record(c["record"])[1], c["expect"])

    def test_head_cases(self):
        from darnit_protocol.operators import verify_signed_head
        recs = self.records()
        for c in OPS["head_cases"]:
            with self.subTest(c["name"]):
                self.assertEqual(verify_signed_head(c["head"], recs[c["operator"]])[1], c["expect"], c.get("note", ""))

    def test_equivocation_is_detected(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from darnit_protocol.operators import find_equivocation, sign_head
        rec = OPS["operators"][0]
        honest = OPS["chain"]["heads"][0]
        a1 = Ed25519PrivateKey.from_private_bytes(bytes([1]) * 32)  # vector-only seed
        forked = sign_head(a1, opid=rec["operator_id"], key_id="a1", prev_head=ZERO_HEAD,
                           root=bytes(32), k=1, t_k=honest["t_k"], n_k=0)
        self.assertEqual(find_equivocation([honest], [rec]), [])
        proofs = find_equivocation([honest, forked], [rec])
        self.assertEqual(len(proofs), 1)
        self.assertNotEqual(proofs[0][0]["head_hex"], proofs[0][1]["head_hex"])
        # A forged head that does not verify is not proof against the operator.
        self.assertEqual(find_equivocation([honest, dict(forked, sig_hex="00" * 64)], [rec]), [])


if __name__ == "__main__":
    unittest.main()
