"""The state transition function APPLY(L, r) -> (outcome, reason, L') (SPEC §4)."""
import copy
from dataclasses import dataclass, field

from .schema import validate_reaction

ACCEPT, FLAG, QUARANTINE, REJECT = "ACCEPT", "FLAG", "QUARANTINE", "REJECT"

DEFAULT_WPM = 238
TIMING_MULTIPLIER = 3
DECISION_SIGNALS = ("choice", "rank", "binary")


@dataclass
class LedgerState:
    """L = (accepted and flagged reactions, studies, quarantine pool, usage)."""
    studies: dict = field(default_factory=dict)        # study_id -> study object
    recorded: list = field(default_factory=list)       # ACCEPT and FLAG reactions, in order
    flags: dict = field(default_factory=dict)          # reaction_id -> reason
    quarantine: list = field(default_factory=list)     # QUARANTINE reactions (never in a batch)
    seen: set = field(default_factory=set)             # (rater_hash, study_id, prompt_id)
    used: dict = field(default_factory=dict)           # study_id -> attention units drawn
    per_rater: dict = field(default_factory=dict)      # (rater_hash, study_id) -> non-rejected reactions

    def scored(self):
        """Reactions that count toward public scores: ACCEPT only."""
        return [r for r in self.recorded if r["reaction_id"] not in self.flags]


def t_min_ms(reaction):
    words = reaction["task"].get("stimulus_words")
    if not words:
        return 0
    wpm = reaction["rater"].get("reading_speed_wpm") or DEFAULT_WPM
    return 60000 * words / (TIMING_MULTIPLIER * wpm)


def _decision_time(reaction):
    for s in reaction["signals"]:
        if s["type"] in DECISION_SIGNALS:
            return s["t_ms"]
    return None


def apply(state, r):
    """Apply one reaction. Returns (outcome, reason, new_state). Never mutates `state`."""
    if validate_reaction(r):
        return REJECT, "MALFORMED", state

    study = state.studies.get(r["study_id"])
    if study is None or study["status"] != "live":
        return REJECT, "STUDY_NOT_LIVE", state
    if r["task"]["type"] != study["task_type"]:
        return REJECT, "TASK_MISMATCH", state
    if r["rater"]["kind"] != "human":
        return REJECT, "AGENT_CANNOT_REACT", state
    if study["consent_use"] not in r["consent"]["scope"]:
        return REJECT, "CONSENT_SCOPE", state
    if study.get("pool") == "teaching" and "training_license" not in r["consent"]["scope"]:
        return REJECT, "CONSENT_SCOPE", state
    if study.get("deception") and r.get("debriefed") is not True:
        return REJECT, "NOT_DEBRIEFED", state
    if study["blind"]:
        reveal = r.get("reveal_t_ms")
        if not r["blind"] or (reveal is not None and any(s["t_ms"] >= reveal for s in r["signals"])):
            return REJECT, "BLINDING_BROKEN", state

    key = (r["rater"]["rater_hash"], r["study_id"], r["task"]["prompt_id"])
    if key in state.seen and not study["retries_allowed"]:
        return REJECT, "DUPLICATE", state
    rkey = (r["rater"]["rater_hash"], r["study_id"])
    cap = study.get("max_reactions_per_rater")
    if cap is not None and state.per_rater.get(rkey, 0) >= cap:
        return REJECT, "RATER_CAP_REACHED", state
    if state.used.get(r["study_id"], 0) >= study["attention"]["cap"]:
        return REJECT, "BUDGET_EXHAUSTED", state

    new = copy.deepcopy(state)
    new.seen.add(key)
    new.per_rater[rkey] = new.per_rater.get(rkey, 0) + 1

    if r["rater"]["verification_tier"] < study["min_verification_tier"]:
        new.quarantine.append(r)
        return QUARANTINE, "TIER_BELOW_MINIMUM", new
    accepted = study.get("accepted_methods")
    if accepted is not None and r["rater"].get("method") not in accepted:
        new.quarantine.append(r)
        return QUARANTINE, "METHOD_NOT_ACCEPTED", new

    new.recorded.append(r)
    new.used[r["study_id"]] = new.used.get(r["study_id"], 0) + 1

    t = _decision_time(r)
    if t is not None and t < t_min_ms(r):
        new.flags[r["reaction_id"]] = "TOO_FAST"
        return FLAG, "TOO_FAST", new
    q = r.get("quality", {})
    if q.get("attention_passed") is False or q.get("calibration_passed") is False:
        new.flags[r["reaction_id"]] = "QUALITY_CHECK_FAILED"
        return FLAG, "QUALITY_CHECK_FAILED", new

    return ACCEPT, "OK", new
