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
