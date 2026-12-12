"""The local operator behind ask-humans: keys, asks, the reaction log, closing and signing.

Everything lives in one folder (DARNIT_ASK_HOME, default ~/.darnit-ask). Files
are the source of truth and every operation takes a file lock, so the MCP
server, the vote page and the command line can all be running at once.

Reactions are only ever created by `submit_vote`, which the vote page calls for
a person. Nothing here lets an agent mint a verified reaction: without a code
handed out by the human operator (or another DIP-0008 method), a vote is tier 0
and is quarantined by APPLY.
"""
import contextlib
import json
import os
import re
import secrets
import time
from pathlib import Path

from darnit_protocol import LedgerState, apply, commit, content_hash, merkle_root, validate_study, ZERO_HEAD
from darnit_protocol import operators as ops
from darnit_protocol import verification as ver
from darnit_protocol.badge import badge_svg, readme_snippet, shields_endpoint
from darnit_protocol.results import PRIVACY_FLOOR, build_result, sign_result, tally

try:
    import fcntl
except ImportError:  # Windows: no file lock; run one process at a time
    fcntl = None

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    HAVE_CRYPTO = True
except ImportError:  # the tool still collects reactions; it just cannot sign heads, results or badges
    HAVE_CRYPTO = False

MAX_OPTIONS, MIN_OPTIONS = 4, 2
MAX_TEXT = 600
CONSENT_VERSION = "ask-v1"
DEFAULT_CAP = 2000
MAX_UNVERIFIED = 5000   # unverified picks kept per ask; they never count, so there is no reason to keep more
SLOTS = "ABCD"


class AskError(Exception):
    """Something the caller got wrong; the message is safe to show."""


def now_utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _words(text):
    return len(re.findall(r"\S+", text or ""))


def default_home():
    return Path(os.environ.get("DARNIT_ASK_HOME") or Path.home() / ".darnit-ask")


class Store:
    def __init__(self, home=None, clock=now_utc):
        self.home = Path(home) if home else default_home()
        self.clock = clock
        (self.home / "asks").mkdir(parents=True, exist_ok=True)
        (self.home / "results").mkdir(exist_ok=True)
        with self._lock():
            self._init_keys()

    # ---------- files ----------

    @contextlib.contextmanager
    def _lock(self):
        with open(self.home / ".lock", "w") as f:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                if fcntl:
                    fcntl.flock(f, fcntl.LOCK_UN)

    def _read(self, name, default=None):
        p = self.home / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

    def _write(self, name, obj):
        p = self.home / name
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(p)

    def _lines(self, name):
        p = self.home / name
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()] if p.exists() else []

    def _append(self, name, obj):
        with open(self.home / name, "a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    def _secret(self, name, make):
        p = self.home / name
        if not p.exists():
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(make())
        return bytes.fromhex(p.read_text().strip())

    def _init_keys(self):
        self.rater_key = self._secret("rater.key", lambda: secrets.token_hex(32))
        self.private_key = None
        if HAVE_CRYPTO:
            self.private_key = Ed25519PrivateKey.from_private_bytes(self._secret("operator.key", lambda: secrets.token_hex(32)))
            if not (self.home / "operator.json").exists():
                pub = ops.raw_public_key(self.private_key)
                self._write("operator.json", {
                    "schema": "darnit.operator/0.1",
                    "operator_id": ops.operator_id(pub),
                    "name": os.environ.get("DARNIT_ASK_OPERATOR_NAME") or "ask-humans (local)",
                    "url": os.environ.get("DARNIT_ASK_OPERATOR_URL") or "https://darnit.ai/lab",
                    "keys": [{"key_id": "k1", "alg": "ed25519", "public_key_hex": pub.hex(), "valid_from": self.clock(), "valid_until": None}],
                    "verification": {"tiers": [3], "methods": ["cohort_code"]},
                    "conformance": {"spec_version": "0.1.7", "vectors_passed": True},
                })
        self.record = self._read("operator.json")
        self.operator_id = self.record["operator_id"] if self.record else None

    # ---------- state ----------

    def _asks(self):
        return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.home / "asks").glob("*.json"))}

    def _state(self, asks=None):
        """Rebuild L from the log. The log is append-only; nothing is ever edited."""
        asks = self._asks() if asks is None else asks
        state = LedgerState(studies={a["study"]["study_id"]: a["study"] for a in asks.values()})
        for entry in self._lines("ledger.jsonl"):
            r, outcome = entry["reaction"], entry["outcome"]
            state.seen.add((r["rater"]["rater_hash"], r["study_id"], r["task"]["prompt_id"]))
            rkey = (r["rater"]["rater_hash"], r["study_id"])
            state.per_rater[rkey] = state.per_rater.get(rkey, 0) + 1
            if outcome == "QUARANTINE":
                state.quarantine.append(r)
                continue
            state.recorded.append(r)
            state.used[r["study_id"]] = state.used.get(r["study_id"], 0) + 1
            if outcome == "FLAG":
                state.flags[r["reaction_id"]] = entry["reason"]
        return state

    def get_ask(self, ask_id):
        ask = self._read(f"asks/{ask_id}.json") if re.fullmatch(r"[a-z0-9]{6,16}", str(ask_id)) else None
        if not ask:
            raise AskError(f"no ask with id {ask_id!r}")
        return ask

    # ---------- asking ----------

    def create_ask(self, question, options, context="", author="", label="", max_humans=DEFAULT_CAP):
        question, context = str(question or "").strip(), str(context or "").strip()
        options = [str(o).strip() for o in (options or [])]
        if not 8 <= len(question) <= MAX_TEXT:
            raise AskError(f"the question must be 8 to {MAX_TEXT} characters")
        if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
            raise AskError(f"give {MIN_OPTIONS} to {MAX_OPTIONS} options for people to choose between")
        if any(not o or len(o) > MAX_TEXT for o in options) or len(set(options)) != len(options) or len(context) > MAX_TEXT:
            raise AskError(f"options must be different, non-empty and at most {MAX_TEXT} characters each")
        if label and not re.fullmatch(r"[a-z]{2,16}-checked", label):
            raise AskError("label must look like funny-checked or human-checked")
        with self._lock():
            ask_id = secrets.token_hex(4)
            prompt_text = question + ("\n\n" + context if context else "")
            author = re.sub(r"[^A-Za-z0-9._/-]", "", author)[:64] or "agent/unspecified"
            spec = {
                "question": question,
                "prompt_hash": content_hash(prompt_text),
                "option_hashes": [content_hash(o) for o in options],
                "signals": ["choice"],
                "exclusions": ["too_fast"],
                "scoring": "pick_rate",
            }
            nonce = secrets.token_bytes(32)
            study = {
                "schema": "darnit.study/0.1",
                "study_id": f"ask/{ask_id}",
                "question": question,
                "task_type": "pairwise" if len(options) == 2 else "rank",
                "prompt_battery": f"ask/{ask_id}",
                "models": [author],
                "blind": True,
                "min_verification_tier": 1,
                "signals_collected": ["choice"],
                "consent_use": "aggregate",
                "public_score": "pick_rate",
                "retries_allowed": False,
                "status": "live",
                "commitment": commit(spec, nonce),
                "attention": {"cap": int(max_humans), "price_usd": 0, "seconds_per_task": 15, "paid_panel": False},
                "max_reactions_per_rater": 1,
            }
            if self.operator_id:
                study["operator_id"] = self.operator_id
            problems = validate_study(study)
            if problems:
                raise AskError("could not build a valid study: " + "; ".join(problems[:2]))
            ask = {"ask_id": ask_id, "question": question, "context": context, "options": options, "author": author,
                   "label": label or None, "prompt_text": prompt_text, "created_at": self.clock(),
                   "study": study, "spec": spec, "nonce_hex": nonce.hex()}
            self._write(f"asks/{ask_id}.json", ask)
            return ask

    def list_asks(self):
        return [{"ask_id": a["ask_id"], "question": a["question"], "status": "open" if a["study"]["status"] == "live" else "closed",
                 "created_at": a["created_at"]} for a in self._asks().values()]

    # ---------- codes (a human operator action; never exposed as an MCP tool) ----------

    def issue_codes(self, cohort_id, count):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,31}", cohort_id):
            raise AskError("cohort id: lowercase letters, digits and dashes, e.g. mkt-420")
        if not 1 <= count <= 5000:
            raise AskError("count must be 1 to 5000")
        with self._lock():
            cohorts = self._read("cohorts.json", {})
            start = cohorts.get(cohort_id, 0)
            if start + count > 0x10000:
                raise AskError("a cohort holds at most 65536 codes")
            cohorts[cohort_id] = start + count
            self._write("cohorts.json", cohorts)
            return ver.cohort_codes(self.rater_key, cohort_id, count, start=start)

    def _verify_code(self, code):
        for cohort_id, issued in (self._read("cohorts.json", {}) or {}).items():
            try:
                return ver.verify_cohort_code(self.rater_key, cohort_id, code, issued=issued)
            except ver.VerificationError as e:
                if e.code == "BAD_CODE_FORMAT":
                    raise
        raise ver.VerificationError("BAD_CODE")

    # ---------- reacting (people only, through the vote page) ----------

    def submit_vote(self, ask_id, order, pick, t_ms, session_token, code=None):
        """Record one person's pick. Returns {"outcome", "reason", "verified", "tier"}."""
        with self._lock():
            asks = self._asks()
            ask = asks.get(ask_id)
            if not ask:
                raise AskError("this question does not exist")
            n = len(ask["options"])
            if sorted(order) != list(range(n)) or pick not in list(SLOTS[:n]):
                raise AskError("that vote does not match the question")
            verified = self._verify_code(code) if code else None
            if verified:
                rater = ver.rater_for(verified, self.rater_key, cohort=[f"cohort:{verified.detail['cohort']}"])
            else:
                rater = ver.unverified_rater(self.rater_key, session_token)
            study = ask["study"]
            reaction = {
                "schema": "darnit.reaction/0.1",
                "reaction_id": "ask_" + secrets.token_hex(8),
                "study_id": study["study_id"],
                "task": {"type": study["task_type"], "prompt_id": ask_id, "prompt_hash": ask["spec"]["prompt_hash"],
                         "stimulus_words": _words(ask["prompt_text"]) + sum(_words(o) for o in ask["options"])},
                "outputs": [{"slot": SLOTS[i], "model": ask["author"], "version": "draft", "output_hash": content_hash(ask["options"][j])}
                            for i, j in enumerate(order)],
                "signals": [{"type": "choice", "value": pick, "t_ms": max(0, int(t_ms))}],
                "rater": rater,
                "consent": {"scope": ["aggregate"], "version": CONSENT_VERSION},
                "blind": True,
                "reveal_t_ms": None,
                "created_at": self.clock(),
            }
            state = self._state(asks)
            outcome, reason, _ = apply(state, reaction)
            if outcome == "QUARANTINE" and sum(1 for r in state.quarantine if r["study_id"] == study["study_id"]) >= MAX_UNVERIFIED:
                return {"outcome": "REJECT", "reason": "UNVERIFIED_POOL_FULL", "verified": False, "tier": 0}
            if outcome != "REJECT":
                self._append("ledger.jsonl", {"outcome": outcome, "reason": reason, "reaction": reaction})
            return {"outcome": outcome, "reason": reason, "verified": bool(verified), "tier": rater["verification_tier"]}

    # ---------- reading ----------

    def _picks(self, ask, reactions):
        by_hash = {t["output_hash"]: t["picks"] for t in tally(reactions)}
        return [{"option": o, "picks": by_hash.get(content_hash(o), 0)} for o in ask["options"]]

    def summary(self, ask_id, vote_url=None):
        with self._lock():
            ask = self.get_ask(ask_id)
            state = self._state()
        sid = ask["study"]["study_id"]
        scored = [r for r in state.scored() if r["study_id"] == sid]
        quarantined = [r for r in state.quarantine if r["study_id"] == sid]
        flagged = sum(1 for r in state.recorded if r["study_id"] == sid and r["reaction_id"] in state.flags)
        humans = len({r["rater"]["rater_hash"] for r in scored})
        out = {
            "ask_id": ask_id,
            "question": ask["question"],
            "status": "open" if ask["study"]["status"] == "live" else "closed",
            "verified": {
                "humans": humans,
                "picks": self._picks(ask, scored),
                "methods": sorted({r["rater"].get("method", "") for r in scored} - {""}),
            },
            "unverified": {
                "count": len(quarantined),
                "picks": self._picks(ask, quarantined),
                "note": "Not checked as distinct real people. A hint only: never report these as verified humans.",
            },
            "flagged_too_fast": flagged,
            "can_be_public": humans >= PRIVACY_FLOOR,
            "privacy": f"Under {PRIVACY_FLOOR} verified people, this is private feedback for whoever asked. Do not publish the counts.",
        }
        if vote_url:
            out["vote_url"] = vote_url
        if humans + len(quarantined) == 0:
            out["next"] = "Nobody has answered yet. A person has to open the link; this tool cannot answer for them."
        return out

    # ---------- closing ----------

    def _batch_pending(self, state):
        """Close a batch over every recorded reaction not yet in one. Returns the list of signed heads."""
        heads = self._lines("heads.jsonl")
        done = sum(h["n_k"] for h in heads)
        pending = state.recorded[done:]
        if pending:
            prev = bytes.fromhex(heads[-1]["head_hex"]) if heads else ZERO_HEAD
            head = ops.sign_head(self.private_key, opid=self.operator_id, key_id="k1", prev_head=prev,
                                 root=merkle_root(pending), k=len(heads) + 1, t_k=self.clock(), n_k=len(pending))
            self._append("heads.jsonl", head)
            heads.append(head)
        return heads

    def close(self, ask_id):
        """Stop taking answers, seal the log, and sign the result. Makes a badge only for a public result."""
        with self._lock():
            ask = self.get_ask(ask_id)
            if ask["study"]["status"] == "live":
                ask["study"]["status"] = "closed"
                ask["closed_at"] = self.clock()
                self._write(f"asks/{ask_id}.json", ask)
            state = self._state()
            sid = ask["study"]["study_id"]
            scored = [r for r in state.scored() if r["study_id"] == sid]
            out = {"ask_id": ask_id, "status": "closed", "verified_humans": len({r["rater"]["rater_hash"] for r in scored})}
            if not scored:
                out["note"] = "No verified reactions, so there is nothing to sign."
                return out
            if not self.private_key:
                out["note"] = "Install the 'cryptography' package to sign results and make badges."
                return out
            heads = self._batch_pending(state)
            # Which batches hold this study's recorded reactions.
            ks, offset = set(), 0
            for h in heads:
                if any(r["study_id"] == sid for r in state.recorded[offset:offset + h["n_k"]]):
                    ks.add(h["k"])
                offset += h["n_k"]
            last = heads[max(ks) - 1]
            flagged = sum(1 for r in state.recorded if r["study_id"] == sid and r["reaction_id"] in state.flags)
            result = sign_result(self.private_key, build_result(
                ask["study"], scored, operator_id=self.operator_id, issued_at=self.clock(), flagged=flagged,
                batches={"from_k": min(ks), "to_k": max(ks), "head_hex": last["head_hex"]}, label=ask.get("label")), "k1")
            folder = f"results/{ask_id}"
            self._write(f"{folder}/darnit-result.json", result)
            self._write(f"{folder}/operator.json", self.record)
            self._write(f"{folder}/head.json", last)
            self._write(f"{folder}/reveal.json", {"study_id": sid, "commitment": ask["study"]["commitment"], "spec": ask["spec"], "nonce_hex": ask["nonce_hex"]})
            out.update(visibility=result["visibility"], folder=str(self.home / folder),
                       verify=f"python3 tools/badge.py verify {self.home / folder}/darnit-result.json {self.home / folder}/operator.json --head {self.home / folder}/head.json")
            if result["visibility"] == "public":
                (self.home / folder / "darnit-badge.svg").write_text(badge_svg(result), encoding="utf-8")
                self._write(f"{folder}/darnit-badge.json", shields_endpoint(result))
                out["badge"] = str(self.home / folder / "darnit-badge.svg")
                out["readme_line"] = readme_snippet(result)
            else:
                out["note"] = (f"Signed as private feedback: {out['verified_humans']} verified people. "
                               f"A public result and badge need at least {PRIVACY_FLOOR}.")
            return out
