"""Interoperability helpers (SPEC §10a, DIP-0005): bridging score and attestation export."""
from collections import defaultdict

from .ledger import leaf_hash

MIN_GROUP_RATERS = 200
DECISION_SIGNALS = ("choice", "rank", "binary")


def _choice(reaction):
    for s in reaction["signals"]:
        if s["type"] in DECISION_SIGNALS:
            return s.get("value")
    return None


def _model_of_slot(reaction, slot):
    for o in reaction["outputs"]:
        if o["slot"] == slot:
            return o["model"]
    return None


def bridging_scores(reactions, group_prefix="", min_raters=MIN_GROUP_RATERS):
    """Bridging score per model for pairwise reactions.

    For each model, its win rate within each audience group (a cohort label,
    optionally filtered by prefix such as "lang:"), then the minimum across groups
    that have at least `min_raters` distinct raters. Models seen in no qualifying
    group are omitted. Returns {model: {"bridge": float, "groups": {group: winrate}}}.
    """
    wins = defaultdict(lambda: defaultdict(int))     # model -> group -> wins
    games = defaultdict(lambda: defaultdict(int))    # model -> group -> appearances
    raters = defaultdict(set)                        # group -> rater hashes
    for r in reactions:
        if r["task"]["type"] != "pairwise":
            continue
        picked = _choice(r)
        if picked is None:
            continue
        groups = [g for g in r["rater"].get("cohort", []) if g.startswith(group_prefix)]
        for g in groups:
            raters[g].add(r["rater"]["rater_hash"])
            for o in r["outputs"]:
                games[o["model"]][g] += 1
                if o["slot"] == picked:
                    wins[o["model"]][g] += 1
    out = {}
    for model, by_group in games.items():
        rates = {g: wins[model][g] / n for g, n in by_group.items() if len(raters[g]) >= min_raters and n}
        if rates:
            out[model] = {"bridge": min(rates.values()), "groups": rates}
    return out


def to_attestation(reaction):
    """Minimal attestation for export (e.g. to the Ethereum Attestation Service).

    Carries no rater pseudonym, cohort or timing: only what is needed to show
    which outputs were judged, the decision, the rater's tier and the leaf hash
    that proves the reaction is in a published batch.
    """
    return {
        "schema": "darnit.attestation/0.1",
        "study_id": reaction["study_id"],
        "prompt_hash": reaction["task"]["prompt_hash"],
        "output_hashes": [o["output_hash"] for o in reaction["outputs"]],
        "decision": _choice(reaction),
        "verification_tier": reaction["rater"]["verification_tier"],
        "leaf_hash": "sha256:" + leaf_hash(reaction).hex(),
    }
