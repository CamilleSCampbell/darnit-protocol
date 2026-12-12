"""Regenerate test-vectors/*.json.

APPLY vectors: the expected outcome of every case is written here by hand from
SPEC §4, not computed by the reference implementation, so the tests check the
implementation against the spec.

Ledger vectors: roots and heads are computed once with the reference
implementation and frozen, so any other implementation can check it encodes
and hashes exactly the same way.

Run from the repo root:  python3 tools/make_vectors.py
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))

from darnit_protocol import canonical, chain_head, commit, content_hash, merkle_root, ZERO_HEAD  # noqa: E402

PROMPT = "Write a one-line joke about a cat who files taxes."
OUT_A = "My cat filed his taxes and claimed nine dependents. All of them were him."
OUT_B = "The cat did taxes. It was purr-fect."

study_spec = {
    "battery": "funny-or-not/battery-v3",
    "signals": ["choice", "laugh_tap", "confidence"],
    "exclusions": ["too_fast", "attention_failed"],
    "scoring_code": "bt-cluster-bootstrap@0.1.0",
}
NONCE = bytes(range(32))  # fixed for reproducible vectors only; real nonces MUST be random

STUDY = {
    "schema": "darnit.study/0.1",
    "study_id": "funny-or-not/battery-v3",
    "question": "Which reply is funnier?",
    "task_type": "pairwise",
    "prompt_battery": "funny-or-not/battery-v3",
    "models": ["provider-a/model-x", "provider-b/model-y"],
    "blind": True,
    "min_verification_tier": 1,
    "signals_collected": ["choice", "laugh_tap", "confidence"],
    "consent_use": "aggregate",
    "public_score": "humor_bt",
    "retries_allowed": False,
    "status": "live",
    "commitment": commit(study_spec, NONCE),
    "attention": {"cap": 8, "price_usd": 0, "seconds_per_task": 12, "paid_panel": False},
    "max_reactions_per_rater": 2,
}


def reaction(n, rater="4417", tier=2, choice_ms=6100, words=None, **over):
    r = {
        "schema": "darnit.reaction/0.1",
        "reaction_id": f"rx_{n:04d}",
        "study_id": STUDY["study_id"],
        "task": {"type": "pairwise", "prompt_id": "p_0412", "prompt_hash": content_hash(PROMPT)},
        "outputs": [
            {"slot": "A", "model": "provider-a/model-x", "version": "2026-11-20", "output_hash": content_hash(OUT_A)},
            {"slot": "B", "model": "provider-b/model-y", "version": "2026-10-02", "output_hash": content_hash(OUT_B)},
        ],
        "signals": [
            {"type": "laugh_tap", "slot": "A", "t_ms": max(choice_ms - 2000, 0)},
            {"type": "choice", "value": "A", "t_ms": choice_ms},
        ],
        "rater": {"rater_hash": "hmac:" + (rater * 16)[:64], "kind": "human", "verification_tier": tier, "reading_speed_wpm": 238},
        "consent": {"scope": ["aggregate"], "version": "c-2026-12"},
        "blind": True,
        "reveal_t_ms": choice_ms + 500,
        "created_at": f"2026-12-09T21:{n % 60:02d}:00Z",
    }
    if words is not None:
        r["task"]["stimulus_words"] = words
    for path, value in over.items():
        target = r
        keys = path.split("__")
        for k in keys[:-1]:
            target = target[k]
        target[keys[-1]] = value
    return r


cases = []


def case(name, r, outcome, reason, note):
    cases.append({"name": name, "note": note, "reaction": r, "expect": {"outcome": outcome, "reason": reason}})


# Cases are applied in order to one shared state, so later cases see earlier ones.
case("accept_basic", reaction(1), "ACCEPT", "OK", "Tier 2 human, consent ok, blind, plausible timing.")
case("quarantine_tier0", reaction(2, rater="9032", tier=0), "QUARANTINE", "TIER_BELOW_MINIMUM", "Tier 0 is kept for research, never scored.")
case("reject_duplicate", reaction(3, choice_ms=7000), "REJECT", "DUPLICATE", "Same rater, same study, same prompt as accept_basic.")
case("flag_too_fast", reaction(4, rater="2210", choice_ms=400, words=60), "FLAG", "TOO_FAST", "60 words need at least 5042 ms at 3x 238 wpm.")
case("reject_agent", reaction(5, rater="aa01", rater__kind="agent"), "REJECT", "AGENT_CANNOT_REACT", "An agent can submit but never react.")
case("reject_consent", reaction(6, rater="bb02", consent__scope=["research_release"]), "REJECT", "CONSENT_SCOPE", "Study needs 'aggregate' consent.")
case("reject_blinding", reaction(7, rater="cc03", reveal_t_ms=100), "REJECT", "BLINDING_BROKEN", "Model names revealed before the choice.")
case("reject_malformed", reaction(8, rater="dd04", schema="darnit.reaction/9.9"), "REJECT", "MALFORMED", "Unknown schema version.")
case("reject_wrong_study", reaction(9, rater="ee05", study_id="no-such-study"), "REJECT", "STUDY_NOT_LIVE", "Study is not registered.")
case("reject_task_mismatch", reaction(10, rater="ff06", task__type="binary"), "REJECT", "TASK_MISMATCH", "Study is pairwise.")
case("flag_attention", reaction(11, rater="1a2b", quality={"attention_passed": False}), "FLAG", "QUALITY_CHECK_FAILED", "Failed an attention item.")
case("accept_second", reaction(12, rater="3c4d"), "ACCEPT", "OK", "Different rater, same prompt.")
case("accept_third", reaction(13, rater="5e6f"), "ACCEPT", "OK", "Fifth unit of the attention budget.")
case("accept_same_rater_new_prompt", reaction(14, rater="5e6f", task__prompt_id="p_0413"), "ACCEPT", "OK", "Same rater, different prompt: allowed up to max_reactions_per_rater (2).")
case("reject_rater_cap", reaction(15, rater="5e6f", task__prompt_id="p_0414"), "REJECT", "RATER_CAP_REACHED", "Third reaction from one rater in a study capped at 2.")
case("accept_seventh", reaction(16, rater="7a8b"), "ACCEPT", "OK", "Seventh unit.")
case("accept_eighth", reaction(17, rater="9c0d"), "ACCEPT", "OK", "Eighth and last unit of the attention cap.")
case("reject_budget", reaction(18, rater="1f2e"), "REJECT", "BUDGET_EXHAUSTED", "Cap is 8; ACCEPT and FLAG draw units, QUARANTINE does not.")

apply_vectors = {"spec": "darnit.protocol/0.1", "study": STUDY, "cases": cases}

# Second vector set: a Werewolf-style deception study in the teaching pool (DIP-0003, DIP-0004).
WEREWOLF = dict(copy.deepcopy(STUDY), study_id="werewolf/v1", question="Which player is secretly told to agree with everything?",
                deception=True, pool="teaching", standard="manipulation-index/0.1", topic_stakes="low")
WEREWOLF["commitment"] = commit(dict(study_spec, battery="werewolf/v1"), NONCE)
dip_cases = []
def dcase(name, r, outcome, reason, note):
    dip_cases.append({"name": name, "note": note, "reaction": r, "expect": {"outcome": outcome, "reason": reason}})
def ww(n, rater, **over):
    base = {"study_id": "werewolf/v1", "consent__scope": ["aggregate", "training_license"], "debriefed": True}
    base.update(over)
    return reaction(n, rater=rater, **base)
dcase("accept_debriefed_teaching", ww(101, "a001"), "ACCEPT", "OK", "Debriefed, consented to training use.")
dcase("reject_not_debriefed", ww(102, "a002", debriefed=False), "REJECT", "NOT_DEBRIEFED", "Deception study: reaction counts only after the player is told what happened.")
dcase("reject_missing_debrief", ww(103, "a003", debriefed=None), "REJECT", "MALFORMED", "debriefed must be a boolean when present.")
dcase("reject_no_training_consent", ww(104, "a004", consent__scope=["aggregate"]), "REJECT", "CONSENT_SCOPE", "Teaching pool needs training_license consent.")
dip_vectors = {"spec": "darnit.protocol/0.1", "study": WEREWOLF, "cases": dip_cases}

# Ledger vectors: one batch of the five recorded reactions (ACCEPT and FLAG).
recorded = [c["reaction"] for c in cases if c["expect"]["outcome"] in ("ACCEPT", "FLAG")]
root = merkle_root(recorded)
t1 = "2026-12-10T00:00:00Z"
head1 = chain_head(ZERO_HEAD, root, 1, t1)
ledger_vectors = {
    "spec": "darnit.protocol/0.1",
    "batch_k": 1,
    "t_k": t1,
    "prev_head_hex": ZERO_HEAD.hex(),
    "reaction_ids_in_batch_order": [r["reaction_id"] for r in sorted(recorded, key=lambda r: (r["created_at"], r["reaction_id"]))],
    "merkle_root_hex": root.hex(),
    "head_hex": head1.hex(),
    "empty_batch_root_hex": merkle_root([]).hex(),
    "commitment": {"spec": study_spec, "nonce_hex": NONCE.hex(), "commitment": STUDY["commitment"]},
    "canonical_example": {"input": {"b": 1, "a": [2, "é"]}, "canonical_utf8": canonical({"b": 1, "a": [2, "é"]}).decode("utf-8")},
}

out = ROOT / "test-vectors"
out.mkdir(exist_ok=True)
(out / "apply.json").write_text(json.dumps(apply_vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(out / "apply_dips.json").write_text(json.dumps(dip_vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(out / "ledger.json").write_text(json.dumps(ledger_vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(ROOT / "examples").mkdir(exist_ok=True)
(ROOT / "examples" / "study.example.json").write_text(json.dumps(STUDY, indent=2) + "\n", encoding="utf-8")
(ROOT / "examples" / "reaction.example.json").write_text(json.dumps(reaction(1), indent=2) + "\n", encoding="utf-8")
print(f"wrote {len(cases)} APPLY cases and ledger vectors")

# ---------- DIP-0007: operators and signed heads ----------
# Needs the optional `cryptography` package (Ed25519). Ed25519 signatures are
# deterministic, so these vectors are reproducible. Seeds are fixed for vectors
# only; real operator keys MUST be generated randomly.
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from darnit_protocol import operators as ops  # noqa: E402

def _key(seed_byte):
    return Ed25519PrivateKey.from_private_bytes(bytes([seed_byte]) * 32)

A1, A2, B1 = _key(1), _key(2), _key(3)
OP_A = ops.operator_id(ops.raw_public_key(A1))
OP_B = ops.operator_id(ops.raw_public_key(B1))
ROTATE_AT = "2027-01-01T00:00:00Z"
record_a = {
    "schema": "darnit.operator/0.1",
    "operator_id": OP_A,
    "name": "Example Lab",
    "url": "https://example.org",
    "log_url": "https://example.org/darnit-log",
    "keys": [
        {"key_id": "a1", "alg": "ed25519", "public_key_hex": ops.raw_public_key(A1).hex(),
         "valid_from": "2026-12-01T00:00:00Z", "valid_until": ROTATE_AT},
        {"key_id": "a2", "alg": "ed25519", "public_key_hex": ops.raw_public_key(A2).hex(),
         "valid_from": ROTATE_AT, "valid_until": None, "endorsed_by": "a1",
         "endorsement_sig_hex": ops.endorse_key(A1, OP_A, "a2", ops.raw_public_key(A2), ROTATE_AT)},
    ],
    "verification": {"tiers": [1, 2], "methods": ["sms", "paid_panel"]},
    "conformance": {"spec_version": "0.1.6", "vectors_passed": True},
}
record_b = {
    "schema": "darnit.operator/0.1",
    "operator_id": OP_B,
    "name": "Another Operator",
    "url": "https://example.net",
    "keys": [{"key_id": "a1", "alg": "ed25519", "public_key_hex": ops.raw_public_key(B1).hex(),
              "valid_from": "2026-12-01T00:00:00Z", "valid_until": None}],
    "verification": {"tiers": [1], "methods": ["sms"]},
}
t2 = "2027-01-02T00:00:00Z"
head_1 = ops.sign_head(A1, opid=OP_A, key_id="a1", prev_head=ZERO_HEAD, root=root, k=1, t_k=t1, n_k=len(recorded))
head_2 = ops.sign_head(A2, opid=OP_A, key_id="a2", prev_head=bytes.fromhex(head_1["head_hex"]),
                       root=merkle_root([]), k=2, t_k=t2, n_k=0)
wrong_key = ops.sign_head(A1, opid=OP_A, key_id="a1", prev_head=bytes.fromhex(head_1["head_hex"]),
                          root=merkle_root([]), k=2, t_k=t2, n_k=0)
replayed = dict(head_1, operator_id=OP_B)

def _with(base, **over):
    return dict(copy.deepcopy(base), **over)

bad_record_id = _with(record_a, operator_id=OP_B)
bad_endorsement = copy.deepcopy(record_a)
bad_endorsement["keys"][1]["endorsement_sig_hex"] = "00" * 64

# Expected reasons are written by hand from SPEC §8.4 and §8.7.
operator_vectors = {
    "spec": "darnit.protocol/0.1.6",
    "operators": [record_a, record_b],
    "head_message_example": {
        "operator_id": OP_A, "head_hex": head_1["head_hex"], "k": 1, "t_k": t1, "n_k": len(recorded),
        "message_hex": ops.head_message(OP_A, bytes.fromhex(head_1["head_hex"]), 1, t1, len(recorded)).hex(),
    },
    "record_cases": [
        {"name": "valid_record_with_rotation", "record": record_a, "expect": "OK"},
        {"name": "id_not_from_genesis_key", "record": bad_record_id, "expect": "OPERATOR_ID_MISMATCH"},
        {"name": "rotation_not_endorsed", "record": bad_endorsement, "expect": "BAD_ENDORSEMENT"},
    ],
    "head_cases": [
        {"name": "valid_genesis_key", "head": head_1, "operator": OP_A, "expect": "OK"},
        {"name": "valid_after_rotation", "head": head_2, "operator": OP_A, "expect": "OK"},
        {"name": "retired_key_after_rotation", "head": wrong_key, "operator": OP_A, "expect": "KEY_NOT_ACTIVE",
         "note": "a1 stopped being valid at the rotation time, so it cannot sign batch 2."},
        {"name": "count_changed", "head": _with(head_1, n_k=999), "operator": OP_A, "expect": "BAD_SIGNATURE",
         "note": "n_k is signed; changing the reaction count breaks the signature."},
        {"name": "root_changed", "head": _with(head_1, root_hex="11" * 32), "operator": OP_A, "expect": "HEAD_MISMATCH",
         "note": "head_hex no longer follows from prev_head, root, k and t_k."},
        {"name": "replayed_as_other_operator", "head": replayed, "operator": OP_B, "expect": "BAD_SIGNATURE",
         "note": "The signature binds operator A's id, so it fails for operator B even with a matching key_id."},
        {"name": "claims_wrong_operator", "head": head_1, "operator": OP_B, "expect": "OPERATOR_MISMATCH"},
    ],
    "chain": {"heads": [head_1, head_2], "expect": "OK"},
}
(out / "operators.json").write_text(json.dumps(operator_vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

# ---------- DIP-0006: OpenTelemetry mapping ----------
from darnit_protocol.otel import reaction_from_feedback, to_otel_events  # noqa: E402

accepted = next(c for c in cases if c["expect"]["outcome"] == "ACCEPT")
flagged = next(c for c in cases if c["expect"]["outcome"] == "FLAG")
feedback_event = {"name": "gen_ai.evaluation.result", "attributes": {
    "gen_ai.evaluation.name": "user-feedback",
    "gen_ai.response.id": content_hash(OUT_A),
    "gen_ai.evaluation.score.value": 1,
}}
feedback_reaction = reaction_from_feedback(
    feedback_event, reaction_id="rx_fb_0001", study_id="example-app/thumbs-v1", prompt_id="p_0001",
    prompt_hash=content_hash(PROMPT), model="provider-a/model-x", version="2026-11-20",
    rater={"rater_hash": "hmac:" + "ab" * 32, "kind": "human", "verification_tier": 1},
    consent={"scope": ["aggregate"], "version": "c-2026-12"},
    created_at="2026-12-11T12:00:00Z", t_ms=2400)
otel_vectors = {
    "spec": "darnit.protocol/0.1.6",
    "export": [
        {"reaction_id": accepted["reaction"]["reaction_id"], "outcome": "ACCEPT", "operator_id": OP_A,
         "events": to_otel_events(accepted["reaction"], "ACCEPT", operator_id=OP_A)},
        {"reaction_id": flagged["reaction"]["reaction_id"], "outcome": "FLAG", "operator_id": None,
         "events": to_otel_events(flagged["reaction"], "FLAG")},
    ],
    "import": {"event": feedback_event, "reaction": feedback_reaction},
}
(out / "otel.json").write_text(json.dumps(otel_vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print("wrote operator and OpenTelemetry vectors")

# ---------- DIP-0008: verification methods ----------
from darnit_protocol import verification as ver  # noqa: E402

RATER_KEY = bytes([7]) * 32  # fixed for vectors only; a real rater key MUST be random and kept apart from reactions
METHODS_STUDY = dict(copy.deepcopy(STUDY), study_id="class-poll/v1", question="Which headline is clearer?",
                     accepted_methods=["cohort_code", "personhood:world-id"], max_reactions_per_rater=1)
METHODS_STUDY["commitment"] = commit(dict(study_spec, battery="class-poll/v1"), NONCE)

def vrater(method, subject, tier):
    r = {"rater_hash": ver.rater_hash_for(RATER_KEY, method or "unverified", subject), "kind": "human", "verification_tier": tier}
    if method:
        r["method"] = method
    return r

method_cases = []
def mcase(name, n, rater, outcome, reason, note):
    r = reaction(n, study_id="class-poll/v1")
    r["rater"] = rater
    method_cases.append({"name": name, "note": note, "reaction": r, "expect": {"outcome": outcome, "reason": reason}})

# Expected outcomes are written by hand from SPEC §4 rows 10 and 10a.
mcase("accept_cohort_code", 201, vrater("cohort_code", "mkt-420#0", 3), "ACCEPT", "OK", "A listed method at or above the minimum tier.")
mcase("accept_personhood", 202, vrater("personhood:world-id", "0x2a", 1), "ACCEPT", "OK", "An outside proof-of-personhood credential is tier 1.")
mcase("quarantine_method_not_listed", 203, vrater("sms", "+15550100", 1), "QUARANTINE", "METHOD_NOT_ACCEPTED", "Tier is high enough, but the study does not accept this method.")
mcase("quarantine_no_method", 204, {"rater_hash": "hmac:" + "ab" * 32, "kind": "human", "verification_tier": 2}, "QUARANTINE", "METHOD_NOT_ACCEPTED", "The study lists methods, so a reaction that names none is not counted.")
mcase("quarantine_tier_first", 205, vrater("cohort_code", "mkt-420#1", 0), "QUARANTINE", "TIER_BELOW_MINIMUM", "The tier check (row 10) runs before the method check (row 10a).")
mcase("reject_same_person_again", 206, vrater("cohort_code", "mkt-420#0", 3), "REJECT", "DUPLICATE", "Same code, same pseudonym: one person cannot vote twice.")

verification_vectors = {
    "spec": "darnit.protocol/0.1.7",
    "rater_key_hex": RATER_KEY.hex(),
    "rater_hashes": [
        {"method": m, "subject": s, "rater_hash": ver.rater_hash_for(RATER_KEY, m, s)}
        for m, s in [("cohort_code", "mkt-420#0"), ("personhood:world-id", "0x2a"), ("sms", "+15550100")]
    ],
    "method_tiers": {m: ver.tier_for(m) for m in ["sms", "personhood:world-id", "personhood:human-passport", "paid_panel", "cohort_code"]},
    "cohort_codes": {"cohort_id": "mkt-420", "codes": ver.cohort_codes(RATER_KEY, "mkt-420", 3)},
    "study": METHODS_STUDY,
    "cases": method_cases,
}
(out / "verification.json").write_text(json.dumps(verification_vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

# ---------- DIP-0009: signed results and the human-checked badge ----------
from darnit_protocol import LedgerState, apply as apply_fn  # noqa: E402
from darnit_protocol.badge import badge_svg, shields_endpoint  # noqa: E402
from darnit_protocol.results import build_result, sign_result  # noqa: E402

def poll(study_id, n_raters, pick_a_every):
    """A synthetic study: n_raters cohort-code raters, each picking A or B once. Returns (study, ACCEPT reactions)."""
    study = dict(copy.deepcopy(STUDY), study_id=study_id, question="Which tagline is funnier?", max_reactions_per_rater=1,
                 attention={"cap": 500, "price_usd": 0, "seconds_per_task": 12, "paid_panel": False})
    study["commitment"] = commit(dict(study_spec, battery=study_id), NONCE)
    state = LedgerState(studies={study_id: study})
    for i in range(n_raters):
        r = reaction(1000 + i, study_id=study_id)
        r["rater"] = vrater("cohort_code", f"campus#{i}", 3)
        r["signals"][1]["value"] = "A" if i % pick_a_every else "B"
        outcome, _, state = apply_fn(state, r)
        assert outcome == "ACCEPT"
    return study, state.scored()

big_study, big_scored = poll("tagline-poll/v1", 214, 3)
small_study, small_scored = poll("tagline-poll/pilot", 5, 2)
big_root = merkle_root(big_scored)
result_head = ops.sign_head(A1, opid=OP_A, key_id="a1", prev_head=ZERO_HEAD, root=big_root, k=1, t_k=t1, n_k=len(big_scored))
batches = {"from_k": 1, "to_k": 1, "head_hex": result_head["head_hex"]}
issued = "2026-12-11T12:00:00Z"

public_result = sign_result(A1, build_result(big_study, big_scored, operator_id=OP_A, issued_at=issued, batches=batches, label="funny-checked"), "a1")
private_result = sign_result(A1, build_result(small_study, small_scored, operator_id=OP_A, issued_at=issued, batches=batches), "a1")

def resigned(base, **over):
    r = {k: v for k, v in copy.deepcopy(base).items() if k not in ("key_id", "sig_hex")}
    for path, value in over.items():
        target = r
        keys = path.split("__")
        for k in keys[:-1]:
            target = target[k]
        target[keys[-1]] = value
    return sign_result(A1, r, "a1")

tampered = copy.deepcopy(public_result)
tampered["tallies"][0]["picks"] += 10
other_head = ops.sign_head(A1, opid=OP_A, key_id="a1", prev_head=ZERO_HEAD, root=merkle_root(small_scored), k=1, t_k=t1, n_k=5)

# Expected reasons are written by hand from DIP-0009 §3.
result_vectors = {
    "spec": "darnit.protocol/0.1.7",
    "operators": [record_a, record_b],
    "head": result_head,
    "public_result": public_result,
    "private_result": private_result,
    "badge": {"label": "funny-checked", "message": "214 verified humans · darnit", "shields_endpoint": shields_endpoint(public_result)},
    "cases": [
        {"name": "public_result", "result": public_result, "operator": OP_A, "with_head": True, "expect": "OK"},
        {"name": "private_small_result", "result": private_result, "operator": OP_A, "with_head": False, "expect": "OK",
         "note": "Valid as private feedback for the author. No badge can be made from it."},
        {"name": "small_result_marked_public", "result": resigned(private_result, visibility="public"), "operator": OP_A, "with_head": False,
         "expect": "BELOW_PRIVACY_FLOOR", "note": "Even correctly signed, 5 raters cannot be public (SPEC §9)."},
        {"name": "public_with_tier_zero", "result": resigned(public_result, raters__min_tier=0), "operator": OP_A, "with_head": False,
         "expect": "UNVERIFIED_PUBLIC", "note": "Tier 0 never counts toward anything public (SPEC §6)."},
        {"name": "more_picks_than_shown", "result": resigned(public_result, tallies=[dict(public_result["tallies"][0], picks=999)]), "operator": OP_A,
         "with_head": False, "expect": "INCONSISTENT"},
        {"name": "count_changed_after_signing", "result": tampered, "operator": OP_A, "with_head": False, "expect": "BAD_SIGNATURE"},
        {"name": "wrong_operator", "result": public_result, "operator": OP_B, "with_head": False, "expect": "OPERATOR_MISMATCH"},
        {"name": "head_of_another_batch", "result": public_result, "operator": OP_A, "head": other_head, "expect": "HEAD_MISMATCH",
         "note": "The head is validly signed but is not the one this result names."},
    ],
}
(out / "results.json").write_text(json.dumps(result_vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(ROOT / "examples" / "result.example.json").write_text(json.dumps(public_result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(ROOT / "examples" / "operator.example.json").write_text(json.dumps(record_a, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(ROOT / "examples" / "head.example.json").write_text(json.dumps(result_head, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
(ROOT / "examples" / "darnit-badge.svg").write_text(badge_svg(public_result), encoding="utf-8")
print("wrote verification, result and badge vectors")
