"""Batches, Merkle trees, chain heads and inclusion proofs (SPEC §8).

The Merkle tree follows RFC 6962 (Certificate Transparency).
"""
import hashlib
import struct

from .canonical import canonical

ZERO_HEAD = bytes(32)


def _h(data):
    return hashlib.sha256(data).digest()


def leaf_hash(reaction):
    return _h(b"\x00" + canonical(reaction))


def node_hash(left, right):
    return _h(b"\x01" + left + right)


def _split(n):
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def _mth(leaves):
    n = len(leaves)
    if n == 0:
        return _h(b"")
    if n == 1:
        return leaves[0]
    k = _split(n)
    return node_hash(_mth(leaves[:k]), _mth(leaves[k:]))


def batch_order(reactions):
    return sorted(reactions, key=lambda r: (r["created_at"], r["reaction_id"]))


def merkle_root(reactions):
    """Root M_k of a batch. Reactions are ordered by (created_at, reaction_id)."""
    return _mth([leaf_hash(r) for r in batch_order(reactions)])


def inclusion_proof(reactions, index):
    """RFC 6962 audit path for the reaction at `index` in batch order."""
    leaves = [leaf_hash(r) for r in batch_order(reactions)]

    def path(m, d):
        if len(d) <= 1:
            return []
        k = _split(len(d))
        if m < k:
            return path(m, d[:k]) + [_mth(d[k:])]
        return path(m - k, d[k:]) + [_mth(d[:k])]

    return path(index, leaves)


def verify_inclusion(reaction, index, size, proof, root):
    """Check an audit path against a root (RFC 9162 §2.1.3.2)."""
    if index >= size:
        return False
    fn, sn = index, size - 1
    r = leaf_hash(reaction)
    for p in proof:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = node_hash(p, r)
            if not fn & 1:
                while fn & 1 == 0 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            r = node_hash(r, p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root


def chain_head(prev_head, root, k, t_k):
    """h_k = SHA256(h_{k-1} || M_k || uint64_be(k) || utf8(t_k))."""
    return _h(prev_head + root + struct.pack(">Q", k) + t_k.encode("utf-8"))


def signing_message(head, k, t_k, n_k):
    """Superseded by operators.head_message (DIP-0007), which binds the operator id.

    Kept for the v0.1.0-0.1.5 message: h_k || uint64_be(k) || utf8(t_k) || uint64_be(n_k).
    """
    return head + struct.pack(">Q", k) + t_k.encode("utf-8") + struct.pack(">Q", n_k)


def sign_head(private_key, head, k, t_k, n_k):
    """Ed25519 signature over the signing message. Needs the optional `cryptography` package."""
    return private_key.sign(signing_message(head, k, t_k, n_k))


def verify_head(public_key, signature, head, k, t_k, n_k):
    from cryptography.exceptions import InvalidSignature
    try:
        public_key.verify(signature, signing_message(head, k, t_k, n_k))
        return True
    except InvalidSignature:
        return False
