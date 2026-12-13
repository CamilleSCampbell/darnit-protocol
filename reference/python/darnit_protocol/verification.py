"""Verification methods: how an operator knows a rater is one real person (SPEC §6.1, DIP-0008).

A *method* is a named way of establishing a verification tier:

    sms                         tier 1   phone or SMS check plus behavioural checks
    personhood:<provider>       tier 1   an outside proof-of-personhood credential
    paid_panel                  tier 2   paid research panel with attention and calibration checks
    cohort_code                 tier 3   one-time codes handed to a known group (a class, a lab)

Whatever the method, the operator ends up with a *subject*: a stable identifier
for that one person under that method (a World ID nullifier, a wallet address,
a code number). The rater pseudonym is derived from it, so the same person is
always the same rater inside one operator and cannot vote twice by coming back.

Standard library only. The two outside adapters (World ID, Human Passport) call
the provider's HTTP API through an injectable transport; they are written to
the providers' published API references and have not been run against the live
services from this repository.
"""
import hashlib
import hmac
import json
import re
import struct
import urllib.error
import urllib.request
from dataclasses import dataclass, field

RATER_DOMAIN = b"darnit/rater/0.1\x00"
COHORT_DOMAIN = b"darnit/cohort/0.1\x00"

METHOD_PATTERN = r"^[a-z][a-z0-9_]*(:[a-z0-9][a-z0-9-]*)?$"
METHOD_TIERS = {"sms": 1, "paid_panel": 2, "cohort_code": 3}
PERSONHOOD_PREFIX = "personhood:"
PERSONHOOD_TIER = 1


class VerificationError(Exception):
    """A proof was not accepted. `code` is a short machine-readable reason."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Verified:
    """The outcome of a successful check: one person, under one method."""
    method: str
    subject: str                 # stable per person per operator; never stored in a reaction
    tier: int
    detail: dict = field(default_factory=dict)
    expires_at: str | None = None


def tier_for(method):
    """The tier a method establishes. Raises for names outside the registry."""
    if not isinstance(method, str) or not re.match(METHOD_PATTERN, method):
        raise ValueError(f"not a valid method name: {method!r}")
    if method.startswith(PERSONHOOD_PREFIX):
        return PERSONHOOD_TIER
    if method in METHOD_TIERS:
        return METHOD_TIERS[method]
    raise ValueError(f"unknown verification method: {method!r}")


def rater_hash_for(key, method, subject):
    """hmac: + HMAC-SHA256(K, "darnit/rater/0.1" || 0x00 || method || 0x00 || subject)."""
    if not key:
        raise ValueError("the operator's rater key is required")
    if not re.match(METHOD_PATTERN, method):  # also keeps 0x00 out of the method, so the two parts cannot blur
        raise ValueError(f"not a valid method name: {method!r}")
    msg = RATER_DOMAIN + method.encode("utf-8") + b"\x00" + subject.encode("utf-8")
    return "hmac:" + hmac.new(key, msg, hashlib.sha256).hexdigest()


def rater_for(verified, key, cohort=None, reading_speed_wpm=None):
    """The `rater` object of a reaction for a verified person."""
    rater = {
        "rater_hash": rater_hash_for(key, verified.method, verified.subject),
        "kind": "human",
        "verification_tier": verified.tier,
        "method": verified.method,
    }
    if cohort:
        rater["cohort"] = list(cohort)
    if reading_speed_wpm:
        rater["reading_speed_wpm"] = reading_speed_wpm
    return rater


def unverified_rater(key, session_token):
    """Tier 0: a visitor with no check. Never counts toward anything public."""
    return {
        "rater_hash": rater_hash_for(key, "unverified", session_token),
        "kind": "human",
        "verification_tier": 0,
    }


# ---------- cohort codes (tier 3, offline) ----------

_B32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford: no I, L, O, U


def _b32encode(data):
    n = int.from_bytes(data, "big")
    chars = []
    for _ in range((len(data) * 8 + 4) // 5):
        chars.append(_B32[n & 31])
        n >>= 5
    return "".join(reversed(chars))


def _b32decode(text, length):
    n = 0
    for ch in text:
        n = (n << 5) | _B32.index(ch)
    return n.to_bytes(length + 1, "big")[-length:]


def _cohort_tag(key, cohort_id, index):
    msg = COHORT_DOMAIN + cohort_id.encode("utf-8") + b"\x00" + struct.pack(">H", index)
    return hmac.new(key, msg, hashlib.sha256).digest()[:6]


def cohort_code(key, cohort_id, index):
    """One-time code number `index` (0..65535) for a known group. Looks like 4KQ1-CD2E-F3GH4."""
    if not 0 <= index <= 0xFFFF:
        raise ValueError("index must be 0..65535")
    raw = _b32encode(_cohort_tag(key, cohort_id, index) + struct.pack(">H", index))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def cohort_codes(key, cohort_id, count, start=0):
    return [cohort_code(key, cohort_id, i) for i in range(start, start + count)]


def verify_cohort_code(key, cohort_id, code, issued=None):
    """Check a code and return who it is. `issued` (optional) is how many codes were handed out."""
    text = re.sub(r"[\s-]", "", str(code)).upper().replace("O", "0").replace("I", "1").replace("L", "1")
    if len(text) != 13 or any(ch not in _B32 for ch in text):
        raise VerificationError("BAD_CODE_FORMAT")
    raw = _b32decode(text, 8)
    if _b32encode(raw) != text:
        raise VerificationError("BAD_CODE_FORMAT")
    index = struct.unpack(">H", raw[6:])[0]
    if not hmac.compare_digest(raw[:6], _cohort_tag(key, cohort_id, index)):
        raise VerificationError("BAD_CODE")
    if issued is not None and index >= issued:
        raise VerificationError("CODE_NOT_ISSUED")
    return Verified(method="cohort_code", subject=f"{cohort_id}#{index}", tier=METHOD_TIERS["cohort_code"],
                    detail={"cohort": cohort_id})


# ---------- outside proof-of-personhood adapters (tier 1) ----------

def _http_json(method, url, headers=None, body=None, timeout=15):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=dict(headers or {}))
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, json.loads(res.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            return e.code, {}


class WorldIdVerifier:
    """World ID (docs.world.org/world-id/reference/api, verify v4).

    The operator's page collects an IDKit result for one fixed `action` (so the
    nullifier is the same every time the person comes back) and forwards it
    unchanged. Success yields the nullifier as the subject.
    """
    method = "personhood:world-id"

    def __init__(self, rp_id, action, http=_http_json, base_url="https://developer.world.org", allow_non_production=False):
        self.rp_id, self.action, self.http = rp_id, action, http
        self.base_url, self.allow_non_production = base_url.rstrip("/"), allow_non_production

    def verify(self, idkit_result):
        if not isinstance(idkit_result, dict) or not idkit_result.get("responses"):
            raise VerificationError("MALFORMED_PROOF")
        if idkit_result.get("action") != self.action:
            raise VerificationError("ACTION_MISMATCH", "the proof must be for the operator's fixed rater action")
        status, res = self.http("POST", f"{self.base_url}/api/v4/verify/{self.rp_id}", body=idkit_result)
        if status != 200 or res.get("success") is not True:
            raise VerificationError(str(res.get("code") or f"http_{status}"), str(res.get("detail") or ""))
        if res.get("environment", "production") != "production" and not self.allow_non_production:
            raise VerificationError("NOT_PRODUCTION")
        passed = [r for r in res.get("results", []) if r.get("success")]
        nullifier = res.get("nullifier") or next((r.get("nullifier") for r in passed if r.get("nullifier")), None)
        if not nullifier:
            raise VerificationError("NO_NULLIFIER")
        return Verified(method=self.method, subject=str(nullifier).lower(), tier=PERSONHOOD_TIER,
                        detail={"credentials": sorted(str(r.get("identifier")) for r in passed)})


class HumanPassportVerifier:
    """Human Passport (docs.passport.xyz, Stamps API v2 score endpoint).

    The score endpoint says whether an address passes the scorer's threshold. It
    does not prove the voter controls that address: the operator MUST have
    checked that first (for example with Sign-In with Ethereum) and say so by
    passing `address_authenticated=True`.
    """
    method = "personhood:human-passport"

    def __init__(self, scorer_id, api_key, http=_http_json, base_url="https://api.passport.xyz"):
        self.scorer_id, self.api_key, self.http, self.base_url = scorer_id, api_key, http, base_url.rstrip("/")

    def verify(self, address, address_authenticated=False):
        if address_authenticated is not True:
            raise VerificationError("ADDRESS_NOT_AUTHENTICATED")
        if not isinstance(address, str) or not re.match(r"^0x[0-9a-fA-F]{40}$", address):
            raise VerificationError("BAD_ADDRESS")
        status, res = self.http("GET", f"{self.base_url}/v2/stamps/{self.scorer_id}/score/{address}",
                                headers={"X-API-KEY": self.api_key})
        if status != 200:
            raise VerificationError(f"http_{status}", str(res.get("detail") or res.get("error") or ""))
        if res.get("passing_score") is not True:
            raise VerificationError("SCORE_BELOW_THRESHOLD")
        return Verified(method=self.method, subject=address.lower(), tier=PERSONHOOD_TIER,
                        detail={"score": str(res.get("score"))}, expires_at=res.get("expiration_timestamp"))
