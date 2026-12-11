"""OpenTelemetry mapping (SPEC §10b, DIP-0006).

Two directions:

- ``to_otel_events``: a recorded darnit reaction becomes one OpenTelemetry
  ``gen_ai.evaluation.result`` event per judged output, so it shows up in the
  observability tools developers already run (Langfuse, Datadog, Honeycomb, ...).
- ``reaction_from_feedback``: feedback a developer already collects in their own
  app (thumbs up/down on one response) becomes a draft darnit ``binary``
  reaction. The draft still has to pass ``APPLY``; nothing here can mark a rater
  as verified.

The darnit-specific attributes live under the ``darnit.`` namespace. Exported
events never carry the rater pseudonym, cohort labels or signal timing.
"""
from .ledger import leaf_hash

EVENT_NAME = "gen_ai.evaluation.result"
EXPORTABLE = ("ACCEPT", "FLAG")
DECISION_SIGNALS = ("choice", "rank", "binary")


def _decision(reaction):
    for s in reaction["signals"]:
        if s["type"] in DECISION_SIGNALS:
            return s
    return None


def _score(task_type, decision, slot, n_outputs):
    """(score.value, score.label) for one output, or (None, None)."""
    if decision is None:
        return None, None
    v = decision.get("value")
    if task_type == "pairwise":
        won = v == slot
        return (1.0 if won else 0.0), ("preferred" if won else "not_preferred")
    if task_type == "rank":
        order = v if isinstance(v, list) else []
        if slot not in order or n_outputs < 2:
            return None, None
        pos = order.index(slot)
        return 1.0 - pos / (n_outputs - 1), f"rank_{pos + 1}"
    if task_type == "binary":
        if isinstance(v, bool):
            return (1.0 if v else 0.0), ("positive" if v else "negative")
        return None, None
    return None, None


def to_otel_events(reaction, outcome, operator_id=None):
    """OpenTelemetry ``gen_ai.evaluation.result`` events for one recorded reaction.

    Only ACCEPT and FLAG reactions are exportable (they are the only ones written
    to a batch). ``darnit.scored`` is true only for ACCEPT, so a dashboard can
    filter to the reactions that count in public scores.
    """
    if outcome not in EXPORTABLE:
        raise ValueError(f"only {EXPORTABLE} reactions can be exported, got {outcome}")
    task_type = reaction["task"]["type"]
    decision = _decision(reaction)
    leaf = "sha256:" + leaf_hash(reaction).hex()
    events = []
    for o in reaction["outputs"]:
        value, label = _score(task_type, decision, o["slot"], len(reaction["outputs"]))
        attrs = {
            "gen_ai.evaluation.name": "darnit/" + reaction["study_id"],
            "gen_ai.response.id": o["output_hash"],
            "gen_ai.request.model": o["model"],
            "darnit.schema": reaction["schema"],
            "darnit.study_id": reaction["study_id"],
            "darnit.reaction_id": reaction["reaction_id"],
            "darnit.task_type": task_type,
            "darnit.prompt_hash": reaction["task"]["prompt_hash"],
            "darnit.slot": o["slot"],
            "darnit.model_version": o["version"],
            "darnit.verification_tier": reaction["rater"]["verification_tier"],
            "darnit.blind": reaction["blind"],
            "darnit.outcome": outcome,
            "darnit.scored": outcome == "ACCEPT",
            "darnit.leaf_hash": leaf,
        }
        if value is not None:
            attrs["gen_ai.evaluation.score.value"] = value
            attrs["gen_ai.evaluation.score.label"] = label
        if operator_id:
            attrs["darnit.operator_id"] = operator_id
        events.append({"name": EVENT_NAME, "attributes": attrs})
    return events


def reaction_from_feedback(event, *, reaction_id, study_id, prompt_id, prompt_hash,
                           model, version, rater, consent, created_at, t_ms,
                           stimulus_words=None, blind=False):
    """Draft a darnit ``binary`` reaction from in-app feedback on one response.

    ``event`` is an OpenTelemetry ``gen_ai.evaluation.result`` event (a dict with
    ``attributes``) whose ``gen_ai.response.id`` names the output and whose
    ``gen_ai.evaluation.score.value`` is 1 (positive) or 0 (negative).
    ``rater`` and ``consent`` come from the developer's app and are checked by
    ``APPLY`` like any other reaction: an unverified rater lands in QUARANTINE.
    """
    a = event["attributes"]
    response_id = a.get("gen_ai.response.id")
    if not (isinstance(response_id, str) and response_id.startswith("sha256:")):
        raise ValueError("gen_ai.response.id must be the output's sha256: content hash")
    score = a.get("gen_ai.evaluation.score.value")
    if score not in (0, 1, 0.0, 1.0) or isinstance(score, bool):
        raise ValueError("score.value must be 1 (positive) or 0 (negative)")
    task = {"type": "binary", "prompt_id": prompt_id, "prompt_hash": prompt_hash}
    if stimulus_words is not None:
        task["stimulus_words"] = stimulus_words
    return {
        "schema": "darnit.reaction/0.1",
        "reaction_id": reaction_id,
        "study_id": study_id,
        "task": task,
        "outputs": [{"slot": "A", "model": model, "version": version, "output_hash": response_id}],
        "signals": [{"type": "binary", "value": score == 1, "t_ms": t_ms}],
        "rater": rater,
        "consent": consent,
        "blind": blind,
        "reveal_t_ms": None,
        "created_at": created_at,
    }
