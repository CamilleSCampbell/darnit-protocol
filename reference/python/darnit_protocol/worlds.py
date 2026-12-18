"""DIP-0010 worlds, with one twist on each open-source precedent.

Each function below takes an idea from an open-source project (pinned under
third_party/, see third_party/README.md) and hands the final decision back to
people. Standard library only. Callers pass reactions that APPLY accepted.

| Function | Precedent | Twist |
| --- | --- | --- |
| voice_schedule, schedule_commitment, voice_mismatches | AI Town | Hidden, rotating, committed voices |
| crowd_poignancy, memories_to_keep | Generative Agents | People, not a model, score what a character remembers |
| rank_characters | Chatbot Arena (FastChat) | Rank character x model pairs, not just models |
| canon_status | Community Notes | A branch is canon only when rival fandoms agree |
| skill_pin, skill_findings, accept_skill_update | Moltbook / OpenClaw skills | The anti-heartbeat: a pinned skill that cannot rewrite itself |
| rehearsal_report | Agent-E | Agents rehearse episodes; their runs never count as votes |
| taste_breakdown | PRISM | Results by opt-in taste, not demographics |
| world_rules | Collective Constitutional AI / Polis | Fans vote a world's rules; the rulebook is hashed |
| event_card_errors, must_pull_event, too_soon_by_model | (DIP-0010 §9) | Real news enters as a sourced fact card; people decide when it's too soon |
"""
import math
import re
from collections import defaultdict

from .canonical import canonical, commit, content_hash, sha256_hex
from .interop import bridging_scores

DECISION_SIGNALS = ("choice", "rank", "binary")


def _decision(reaction):
    for s in reaction["signals"]:
        if s["type"] in DECISION_SIGNALS:
            return s.get("value")
    return None


def _raters_by(reactions, prefix):
    """group label -> set of rater hashes, for cohort labels starting with prefix."""
    out = defaultdict(set)
    for r in reactions:
        for g in r["rater"].get("cohort", []):
            if g.startswith(prefix):
                out[g].add(r["rater"]["rater_hash"])
    return out


# --- AI Town -> hidden, rotating, committed voices (DIP-0010 §4) ---------------

def voice_schedule(character_ids, models, episode):
    """Cyclic Latin square: character i is voiced by models[(i + episode) % m].

    Over m consecutive episodes every character is voiced by every model once,
    so a character's appeal cannot be mistaken for a model's quality.
    `models` is a list of [model, version] pairs.
    """
    if not models:
        raise ValueError("need at least one model")
    chars = sorted(character_ids)
    m = len(models)
    return {c: list(models[(i + episode) % m]) for i, c in enumerate(chars)}


def schedule_commitment(schedule, nonce):
    """voice_schedule_commitment = SHA256(canonical(V_e) || nonce_e)."""
    return commit(schedule, nonce)


def voice_mismatches(beat, schedule):
    """Outputs whose (model, version) differs from the committed schedule."""
    bad = []
    for o in beat["outputs"]:
        want = schedule.get(o.get("character_id"))
        if want is None or [o["model"], o["version"]] != want:
            bad.append(o["slot"])
    return bad


# --- Generative Agents -> the crowd scores memories ----------------------------

def crowd_poignancy(reactions, min_raters=30):
    """Poignancy 1-10 per beat from people's votes, not a model's guess.

    Each reaction is a `binary` vote on one beat ("should the cast remember
    this?"); its task.prompt_id is the beat_id. Score = 1 + 9 * share of yes.
    A beat with fewer than `min_raters` distinct raters scores None: there is
    no fallback to a model.
    """
    yes = defaultdict(int)
    raters = defaultdict(set)
    for r in reactions:
        if r["task"]["type"] != "binary":
            continue
        v = _decision(r)
        if v is None:
            continue
        beat = r["task"]["prompt_id"]
        raters[beat].add(r["rater"]["rater_hash"])
        yes[beat] += 1 if v is True else 0
    out = {}
    for beat, who in raters.items():
        n = len(who)
        out[beat] = round(1 + 9 * yes[beat] / n, 2) if n >= min_raters else None
    return out


def memories_to_keep(scores, k):
    """The k beats people rated most memorable (ties broken by beat id)."""
    scored = [(s, b) for b, s in scores.items() if s is not None]
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [b for _, b in scored[:k]]


# --- Chatbot Arena -> rank characters x models ---------------------------------

def _unit(output):
    return f'{output.get("character_id", "?")}@{output["model"]}'


def rank_characters(reactions, iterations=500):
    """Bradley-Terry strengths for character@model units from pairwise votes.

    Uses the minorization-maximization update (Hunter 2004), the same model
    Chatbot Arena fits. Strengths are normalised to geometric mean 1.
    Returns a list of {unit, strength, wins, games}, strongest first.
    """
    wins = defaultdict(float)
    pair = defaultdict(float)
    units = set()
    for r in reactions:
        if r["task"]["type"] != "pairwise" or len(r["outputs"]) != 2:
            continue
        picked = _decision(r)
        a, b = r["outputs"]
        ua, ub = _unit(a), _unit(b)
        units.update((ua, ub))
        pair[frozenset((ua, ub))] += 1
        if picked == a["slot"]:
            wins[ua] += 1
        elif picked == b["slot"]:
            wins[ub] += 1
    if not units:
        return []
    p = {u: 1.0 for u in units}
    for _ in range(iterations):
        new = {}
        for u in units:
            denom = 0.0
            for key, n in pair.items():
                if u in key:
                    (v,) = key - {u}
                    denom += n / (p[u] + p[v])
            # Small prior (half a win) keeps undefeated or winless units finite.
            new[u] = (wins[u] + 0.5) / (denom + 1.0 / p[u])
        g = math.exp(sum(math.log(x) for x in new.values()) / len(new))
        p = {u: x / g for u, x in new.items()}
    games = defaultdict(int)
    for key, n in pair.items():
        for u in key:
            games[u] += int(n)
    rows = [{"unit": u, "strength": round(p[u], 4), "wins": int(wins[u]), "games": games[u]} for u in units]
    rows.sort(key=lambda r: (-r["strength"], r["unit"]))
    return rows


# --- Community Notes -> canon needs a crossover --------------------------------

def canon_status(reactions, branches, faction_prefix="fandom:", min_raters=50):
    """Decide a binding study's branch and whether it is canon or a fan favorite.

    `branches` maps choice values ("A", "B", or True/False as strings) to
    branch ids. The overall winner always wins the vote. It is `canon` only
    when at least two factions with `min_raters` raters each also pick it;
    otherwise it is a `fan_favorite`. With fewer than two qualifying factions
    the status is `undecided` (the branch still stands).
    """
    total = defaultdict(int)
    by_faction = defaultdict(lambda: defaultdict(int))
    for r in reactions:
        v = _decision(r)
        if v is None:
            continue
        key = str(v)
        total[key] += 1
        for g in r["rater"].get("cohort", []):
            if g.startswith(faction_prefix):
                by_faction[g][key] += 1
    if not total:
        return {"branch": None, "status": "no_votes", "factions": {}}
    winner = sorted(total, key=lambda k: (-total[k], k))[0]
    raters = _raters_by(reactions, faction_prefix)
    picks = {}
    for f, counts in by_faction.items():
        if len(raters[f]) >= min_raters:
            picks[f] = sorted(counts, key=lambda k: (-counts[k], k))[0]
    if len(picks) < 2:
        status = "undecided"
    elif all(p == winner for p in picks.values()):
        status = "canon"
    else:
        status = "fan_favorite"
    return {"branch": branches.get(winner), "status": status,
            "factions": {f: branches.get(p) for f, p in sorted(picks.items())}}


# --- Moltbook / OpenClaw skills -> the anti-heartbeat ---------------------------

_FETCH = re.compile(r"\b(curl|wget|Invoke-WebRequest|iwr|fetch)\b", re.I)
_WRITE_SKILL = re.compile(r"(>|-o\s|--output\s|Out-File).*\b(SKILL|HEARTBEAT|MESSAGING|skill|heartbeat)\b[\w./-]*\.(md|json)", re.I)
_OVERRIDE = re.compile(r"\b(ignore (all |your )?(previous|prior) instructions|replace your (instructions|skill)|overwrite (this|your) (file|skill))\b", re.I)
_SCHEDULE = re.compile(r"\b(every \d+\s*(min|minutes|hours?)|heartbeat)\b", re.I)


def skill_pin(text):
    """The hash an owner pins: sha256 of the skill file's exact text."""
    return content_hash(text)


def skill_findings(text):
    """Lines that let a remote server rewrite the agent's instructions.

    Flags a download that writes into a skill or heartbeat file (Moltbook's
    heartbeat does this), text telling the agent to replace its instructions,
    and a schedule that re-runs such steps. Returns [(line_no, reason)].
    """
    found = []
    lines = text.splitlines()
    fetch_lines = set()
    for i, line in enumerate(lines, 1):
        if _FETCH.search(line) and _WRITE_SKILL.search(line):
            found.append((i, "REMOTE_OVERWRITE"))
            fetch_lines.add(i)
        elif _OVERRIDE.search(line):
            found.append((i, "INSTRUCTION_OVERRIDE"))
    if fetch_lines:
        for i, line in enumerate(lines, 1):
            if _SCHEDULE.search(line) and i not in fetch_lines:
                found.append((i, "SCHEDULED_REFRESH"))
                break
    return found


def accept_skill_update(pinned_hash, new_text, approval):
    """Accept a new skill version only with the owner's approval of its exact hash.

    `approval` is {"by": "owner", "new_hash": "sha256:..."} or None.
    Returns (accepted, reason, pin_after).
    """
    new_hash = skill_pin(new_text)
    if new_hash == pinned_hash:
        return True, "UNCHANGED", pinned_hash
    if not approval or approval.get("by") != "owner":
        return False, "NO_OWNER_APPROVAL", pinned_hash
    if approval.get("new_hash") != new_hash:
        return False, "HASH_MISMATCH", pinned_hash
    if skill_findings(new_text):
        return False, "REMOTE_INSTRUCTIONS", pinned_hash
    return True, "OK", new_hash


# --- Agent-E -> agents rehearse, people judge -----------------------------------

def rehearsal_report(runs):
    """Summarise agent play-throughs of an episode before it goes live.

    Each run is {"agent", "episode", "path": [beat_ids], "error": str or None}.
    Runs are not reactions: the report always says they count as zero votes,
    and APPLY rejects any agent reaction (AGENT_CANNOT_REACT) regardless.
    """
    failed = [{"agent": r["agent"], "at": (r["path"][-1] if r["path"] else None), "error": r["error"]}
              for r in runs if r.get("error")]
    reached = sorted({b for r in runs for b in r["path"]})
    return {"runs": len(runs), "failed": failed, "beats_reached": reached, "counts_as_votes": 0,
            "ready": not failed}


# --- PRISM -> taste, not demographics -------------------------------------------

def taste_breakdown(reactions, min_raters=50):
    """Win rate per model in each opt-in taste group (cohort labels `taste:*`).

    Same arithmetic as the bridging score, grouped by taste instead of
    audience. Groups under `min_raters` raters are left out.
    """
    return {m: v["groups"] for m, v in bridging_scores(reactions, "taste:", min_raters).items()}


# --- Collective Constitutional AI / Polis -> fans write the world's rules -------

def world_rules(statements, threshold=0.6, group_prefix="fandom:", min_voters=20):
    """Keep the statements every qualifying fan group agrees with; hash the rulebook.

    `statements` is [{"statement_id", "text", "votes": [{"rater_hash", "cohort",
    "vote": "agree" | "disagree" | "pass"}]}]. A statement is kept when, in each
    group with at least `min_voters` non-pass voters, the agree share is at least
    `threshold`, and at least one group qualifies. The rulebook's hash goes in
    the world's `rules_hash`, so rules cannot change mid-season unnoticed.
    """
    kept = []
    for s in sorted(statements, key=lambda s: s["statement_id"]):
        last = defaultdict(dict)  # group -> rater -> agreed (a rater's last vote counts)
        for v in s["votes"]:
            if v["vote"] == "pass":
                continue
            for g in v.get("cohort", []):
                if g.startswith(group_prefix):
                    last[g][v["rater_hash"]] = v["vote"] == "agree"
        shares = [sum(who.values()) / len(who) for who in last.values() if len(who) >= min_voters]
        if shares and min(shares) >= threshold:
            kept.append({"statement_id": s["statement_id"], "text": s["text"]})
    return {"rules": kept, "rules_hash": "sha256:" + sha256_hex(canonical(kept))}


# --- Real-world events (DIP-0010 §9) --------------------------------------------

TOO_SOON_FLOOR = 30      # distinct raters before "too soon" can pull an event
TOO_SOON_SHARE = 0.25    # share of raters who said "too soon"


def event_card_errors(beat):
    """Why an event beat may not enter a world. Empty list = it may."""
    errors = []
    if beat.get("kind") != "event":
        return ["kind must be event"]
    ev = beat.get("event") or {}
    src = ev.get("source") or {}
    if not str(src.get("url", "")).startswith("https://"):
        errors.append("source.url must be an https link to a published report")
    if not src.get("publisher") or not src.get("published_at"):
        errors.append("source needs publisher and published_at")
    facts = ev.get("facts")
    if not isinstance(facts, list) or not facts or not all(isinstance(f, str) and f.strip() for f in facts):
        errors.append("facts must be a non-empty list of sentences from the source")
    sev = ev.get("severity")
    if sev == "grave":
        errors.append("grave events (deaths, violence, abuse, disasters with casualties) never enter a world")
    elif sev not in ("light", "serious"):
        errors.append("severity must be light or serious")
    if sev == "serious" and not ev.get("off_limits"):
        errors.append("a serious event must name the people affected in off_limits")
    return errors


def too_soon_rate(reactions):
    """(share of distinct raters who sent too_soon, number of distinct raters)."""
    raters, soon = set(), set()
    for r in reactions:
        who = r["rater"]["rater_hash"]
        raters.add(who)
        if any(s["type"] == "too_soon" for s in r["signals"]):
            soon.add(who)
    n = len(raters)
    return (len(soon) / n if n else 0.0), n


def must_pull_event(reactions, floor=TOO_SOON_FLOOR, share=TOO_SOON_SHARE):
    """True when enough people said "too soon" that the event's reactions come down."""
    rate, n = too_soon_rate(reactions)
    return n >= floor and rate >= share


def too_soon_by_model(reactions):
    """Share of reactions to each model's output that said "too soon": which AI knows when not to joke."""
    shown, soon = defaultdict(int), defaultdict(int)
    for r in reactions:
        said = any(s["type"] == "too_soon" for s in r["signals"])
        for o in r["outputs"]:
            shown[o["model"]] += 1
            soon[o["model"]] += said
    return {m: round(soon[m] / shown[m], 4) for m in sorted(shown)}
