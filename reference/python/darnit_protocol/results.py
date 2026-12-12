"""Signed results: what an operator states a study found (SPEC §10c, DIP-0009).

A result is a small signed statement: how many distinct verified people
reacted, how often each output was picked, and which signed head of the
operator's log the reactions sit under. It carries no reaction-level data.

Two floors from the spec are enforced when a result is checked:

- §9: nothing is public below 100 distinct raters. Smaller results are
  `"visibility": "private"`: feedback for the study's author, not for
  publication, and never turned into a badge.
- §6: tier 0 never counts toward anything public.

Hashing and checks are standard library only; signing and signature checks
need the optional `cryptography` package.
"""
import hashlib

from .canonical import canonical
from .operators import _active, _opid_bytes, _verify, verify_operator_record, verify_signed_head
from .schema import validate, load_schema

RESULT_DOMAIN = b"darnit/result/0.1\x00"
PRIVACY_FLOOR = 100      # SPEC §9
WIN_FLOOR = 200          # SPEC §10: head-to-head wins
DECISION_SIGNALS = ("choice", "rank", "binary")

RESULT_SCHEMA = load_schema("result.v0.1.schema.json")


def validate_result(result):
    return validate(result, RESULT_SCHEMA)


def _decision(reaction):
    for s in reaction["signals"]:
        if s["type"] in DECISION_SIGNALS:
            return s.get("value")
    return None


def tally(reactions):
    """Per output: how many reactions showed it and how many picked it.

    `choice` picks one slot; `rank` picks the first slot of the order; `binary`
    picks the single output when the value is true.
    """
    rows = {}
    for r in reactions:
        value = _decision(r)
        if isinstance(value, list):
            value = value[0] if value else None
        for o in r["outputs"]:
            row = rows.setdefault(o["output_hash"], {"output_hash": o["output_hash"], "model": o["model"], "shown": 0, "picks": 0})
            row["shown"] += 1
            if value is True or value == o["slot"]:
                row["picks"] += 1
    return sorted(rows.values(), key=lambda t: (-t["picks"], t["output_hash"]))


def build_result(study, scored, *, operator_id, issued_at, batches, flagged=0, label=None):
    """Unsigned result for one study from its ACCEPT reactions (`scored`)."""
    mine = [r for r in scored if r["study_id"] == study["study_id"]]
    raters = {r["rater"]["rater_hash"] for r in mine}
    public = len(raters) >= PRIVACY_FLOOR and study["min_verification_tier"] >= 1
    result = {
        "schema": "darnit.result/0.1",
        "operator_id": operator_id,
        "study_id": study["study_id"],
        "commitment": study["commitment"],
        "question": study["question"],
        "task_type": study["task_type"],
        "issued_at": issued_at,
        "visibility": "public" if public else "private",
        "raters": {
            "distinct": len(raters),
            "min_tier": study["min_verification_tier"],
            "methods": sorted({r["rater"]["method"] for r in mine if r["rater"].get("method")}),
        },
        "reactions": {"accepted": len(mine), "flagged": flagged},
        "tallies": tally(mine),
        "batches": batches,
    }
    if label:
        result["label"] = label
    return result


def result_message(result):
    """darnit/result/0.1 || 0x00 || operator_id(32) || SHA256(canonical(result without key_id and sig_hex))."""
    body = {k: v for k, v in result.items() if k not in ("key_id", "sig_hex")}
    return RESULT_DOMAIN + _opid_bytes(result["operator_id"]) + hashlib.sha256(canonical(body)).digest()


def sign_result(private_key, result, key_id):
    signed = dict(result, key_id=key_id)
    signed["sig_hex"] = private_key.sign(result_message(signed)).hex()
    return signed


def verify_result(result, record, signed_head=None):
    """(ok, reason). Reasons, in check order: MALFORMED, RECORD:<reason>,
    OPERATOR_MISMATCH, BELOW_PRIVACY_FLOOR, UNVERIFIED_PUBLIC, INCONSISTENT,
    UNKNOWN_KEY, KEY_NOT_ACTIVE, BAD_SIGNATURE, HEAD:<reason>, HEAD_MISMATCH, OK.
    """
    if validate_result(result) or "sig_hex" not in result or "key_id" not in result:
        return False, "MALFORMED"
    ok, why = verify_operator_record(record)
    if not ok:
        return False, "RECORD:" + why
    if result["operator_id"] != record["operator_id"]:
        return False, "OPERATOR_MISMATCH"
    if result["visibility"] == "public":
        if result["raters"]["distinct"] < PRIVACY_FLOOR:
            return False, "BELOW_PRIVACY_FLOOR"
        if result["raters"]["min_tier"] < 1:
            return False, "UNVERIFIED_PUBLIC"
    accepted = result["reactions"]["accepted"]
    if result["raters"]["distinct"] > accepted or any(t["picks"] > t["shown"] or t["shown"] > accepted for t in result["tallies"]):
        return False, "INCONSISTENT"
    key = next((k for k in record["keys"] if k["key_id"] == result["key_id"]), None)
    if key is None:
        return False, "UNKNOWN_KEY"
    if not _active(key, result["issued_at"]):
        return False, "KEY_NOT_ACTIVE"
    if not _verify(key["public_key_hex"], result["sig_hex"], result_message(result)):
        return False, "BAD_SIGNATURE"
    if signed_head is not None:
        ok, why = verify_signed_head(signed_head, record)
        if not ok:
            return False, "HEAD:" + why
        b = result["batches"]
        if signed_head["k"] != b["to_k"] or signed_head["head_hex"] != b["head_hex"]:
            return False, "HEAD_MISMATCH"
    return True, "OK"
