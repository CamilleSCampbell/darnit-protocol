"""Canonical encoding, hashing and preregistration commitments (SPEC §7, §8.1)."""
import hashlib
import hmac
import json


def canonical(obj):
    """Canonical JSON bytes: UTF-8, sorted keys, no insignificant whitespace."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def content_hash(text):
    """Hash for prompts and outputs: 'sha256:' + hex digest of the UTF-8 text."""
    return "sha256:" + sha256_hex(text.encode("utf-8"))


def rater_pseudonym(key, account_id):
    """rater_hash = HMAC-SHA256(K, account_id). K must be stored apart from reaction data."""
    return "hmac:" + hmac.new(key, account_id.encode("utf-8"), hashlib.sha256).hexdigest()


def commit(spec, nonce):
    """Preregistration commitment c_s = SHA256(canonical(spec) || nonce)."""
    if len(nonce) != 32:
        raise ValueError("nonce must be 32 bytes")
    return "sha256:" + sha256_hex(canonical(spec) + nonce)


def verify_commitment(commitment, spec, nonce):
    return hmac.compare_digest(commitment, commit(spec, nonce))
