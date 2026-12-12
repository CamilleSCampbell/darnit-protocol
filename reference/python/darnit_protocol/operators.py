"""Operators: anyone can run and sign a darnit log (SPEC §8.4, §8.7, DIP-0007).

An operator is whoever runs a ledger: darnit, a university lab, a company that
wants verified human feedback on its own product. Each operator has an
``operator_id`` derived from its first (genesis) Ed25519 key, publishes an
operator record listing its keys, and signs its daily chain heads with an
operator-bound message so a head from one log can never be passed off as a head
from another.

Hashing and record checks are standard library only. Signing and signature
checks need the optional ``cryptography`` package.
"""
import hashlib
import struct

from .ledger import chain_head, ZERO_HEAD

HEAD_DOMAIN = b"darnit/head/0.1\x00"
KEY_DOMAIN = b"darnit/key/0.1\x00"


# ---------- identifiers ----------

def operator_id(genesis_public_key: bytes) -> str:
    """op: + SHA256 of the 32-byte raw Ed25519 genesis public key."""
    if len(genesis_public_key) != 32:
        raise ValueError("Ed25519 public keys are 32 bytes")
    return "op:" + hashlib.sha256(genesis_public_key).hexdigest()


def _opid_bytes(opid: str) -> bytes:
    if not (isinstance(opid, str) and opid.startswith("op:") and len(opid) == 67):
        raise ValueError("operator_id must be op: followed by 64 hex characters")
    return bytes.fromhex(opid[3:])


# ---------- messages ----------

def head_message(opid, head, k, t_k, n_k):
    """darnit/head/0.1 || 0x00 || operator_id(32) || h_k || uint64_be(k) || utf8(t_k) || uint64_be(n_k)."""
    return (HEAD_DOMAIN + _opid_bytes(opid) + head + struct.pack(">Q", k)
            + t_k.encode("utf-8") + struct.pack(">Q", n_k))


def key_message(opid, key_id, public_key, valid_from):
    """darnit/key/0.1 || 0x00 || operator_id(32) || utf8(key_id) || 0x00 || public_key(32) || utf8(valid_from)."""
    return (KEY_DOMAIN + _opid_bytes(opid) + key_id.encode("utf-8") + b"\x00"
            + public_key + valid_from.encode("utf-8"))


# ---------- crypto (optional dependency) ----------

def _pub(public_key_hex):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))


def _verify(public_key_hex, sig_hex, message):
    from cryptography.exceptions import InvalidSignature
    try:
        _pub(public_key_hex).verify(bytes.fromhex(sig_hex), message)
        return True
    except (InvalidSignature, ValueError):
        return False


def raw_public_key(private_key) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def endorse_key(endorser_private_key, opid, key_id, new_public_key: bytes, valid_from):
    """Signature by the previous key over a new key (key rotation)."""
    return endorser_private_key.sign(key_message(opid, key_id, new_public_key, valid_from)).hex()


def sign_head(private_key, *, opid, key_id, prev_head, root, k, t_k, n_k):
    """Build a signed head object (schema darnit.head/0.1)."""
    head = chain_head(prev_head, root, k, t_k)
    return {
        "schema": "darnit.head/0.1",
        "operator_id": opid,
        "k": k,
        "t_k": t_k,
        "n_k": n_k,
        "prev_head_hex": prev_head.hex(),
        "root_hex": root.hex(),
        "head_hex": head.hex(),
        "key_id": key_id,
        "sig_hex": private_key.sign(head_message(opid, head, k, t_k, n_k)).hex(),
    }


# ---------- checks ----------

def _active(key, t):
    """RFC 3339 UTC strings in the form YYYY-MM-DDTHH:MM:SSZ compare correctly as text."""
    return key["valid_from"] <= t and (key.get("valid_until") is None or t < key["valid_until"])


def verify_operator_record(record):
    """(ok, reason). Checks the id matches the genesis key and every later key is endorsed by the one before it."""
    keys = record.get("keys") or []
    if record.get("schema") != "darnit.operator/0.1" or not keys:
        return False, "MALFORMED"
    if any(k.get("alg") != "ed25519" for k in keys):
        return False, "UNSUPPORTED_ALG"
    if len({k["key_id"] for k in keys}) != len(keys):
        return False, "DUPLICATE_KEY_ID"
    try:
        derived = operator_id(bytes.fromhex(keys[0]["public_key_hex"]))
    except ValueError:
        return False, "MALFORMED"
    if derived != record.get("operator_id"):
        return False, "OPERATOR_ID_MISMATCH"
    for prev, new in zip(keys, keys[1:]):
        if new.get("endorsed_by") != prev["key_id"]:
            return False, "KEY_NOT_ENDORSED"
        msg = key_message(record["operator_id"], new["key_id"], bytes.fromhex(new["public_key_hex"]), new["valid_from"])
        if not _verify(prev["public_key_hex"], new.get("endorsement_sig_hex", ""), msg):
            return False, "BAD_ENDORSEMENT"
    return True, "OK"


def verify_signed_head(signed_head, record):
    """(ok, reason) for one signed head against its operator's record.

    Reasons, in check order: MALFORMED, RECORD:<reason>, OPERATOR_MISMATCH,
    HEAD_MISMATCH, UNKNOWN_KEY, KEY_NOT_ACTIVE, BAD_SIGNATURE, OK.
    """
    sh = signed_head
    need = ("schema", "operator_id", "k", "t_k", "n_k", "prev_head_hex", "root_hex", "head_hex", "key_id", "sig_hex")
    if sh.get("schema") != "darnit.head/0.1" or any(f not in sh for f in need):
        return False, "MALFORMED"
    ok, why = verify_operator_record(record)
    if not ok:
        return False, "RECORD:" + why
    if sh["operator_id"] != record["operator_id"]:
        return False, "OPERATOR_MISMATCH"
    head = chain_head(bytes.fromhex(sh["prev_head_hex"]), bytes.fromhex(sh["root_hex"]), sh["k"], sh["t_k"])
    if head.hex() != sh["head_hex"]:
        return False, "HEAD_MISMATCH"
    key = next((k for k in record["keys"] if k["key_id"] == sh["key_id"]), None)
    if key is None:
        return False, "UNKNOWN_KEY"
    if not _active(key, sh["t_k"]):
        return False, "KEY_NOT_ACTIVE"
    if not _verify(key["public_key_hex"], sh["sig_hex"], head_message(sh["operator_id"], head, sh["k"], sh["t_k"], sh["n_k"])):
        return False, "BAD_SIGNATURE"
    return True, "OK"


def verify_chain(signed_heads):
    """(ok, reason) that heads of one operator form an unbroken chain from h_0.

    Signatures are checked separately with ``verify_signed_head``.
    """
    heads = sorted(signed_heads, key=lambda h: h["k"])
    if not heads:
        return True, "OK"
    if len({h["operator_id"] for h in heads}) != 1:
        return False, "MIXED_OPERATORS"
    prev = ZERO_HEAD.hex()
    for expected_k, h in enumerate(heads, start=1):
        if h["k"] != expected_k:
            return False, "GAP"
        if h["prev_head_hex"] != prev:
            return False, "BROKEN_LINK"
        prev = h["head_hex"]
    return True, "OK"


def find_equivocation(signed_heads, records):
    """Pairs of validly signed heads from one operator with the same k but different head.

    Either head alone is fine; the pair is proof that the operator showed
    different histories to different people.
    """
    by_op = {r["operator_id"]: r for r in records}
    seen = {}
    proofs = []
    for h in signed_heads:
        rec = by_op.get(h.get("operator_id"))
        if rec is None or not verify_signed_head(h, rec)[0]:
            continue
        key = (h["operator_id"], h["k"])
        for other in seen.get(key, []):
            if other["head_hex"] != h["head_hex"]:
                proofs.append((other, h))
        seen.setdefault(key, []).append(h)
    return proofs
