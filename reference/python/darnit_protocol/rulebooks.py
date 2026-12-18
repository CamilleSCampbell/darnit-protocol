"""DIP-0011: world rulebooks and the episode loop.

The protocol fixes the shape of a rulebook and the order of an episode; each
world fills in its own rules. Characters only propose. Anything that changes
another character's fate is decided by people, through a binding study.
Standard library only.
"""
import hashlib

from .canonical import canonical, content_hash, sha256_hex
from .schema import load_schema, validate

RULEBOOK_SCHEMA = load_schema("rulebook.v0.1.schema.json")

# DIP-0010 §8.5: every world must forbid these inside beats.
REQUIRED_FORBIDDEN = ("real_people", "links", "run_commands", "payment_requests", "contact_details")
# Actions that change another character's fate. They must resolve by vote.
FATE_ACTIONS = ("eliminate", "exile", "betray", "fire", "injure", "steal", "expose")


class RuleViolation(ValueError):
    """An episode step that the rulebook does not allow."""


def rulebook_errors(rb):
    """Schema errors plus the rules no world may waive. Empty list = valid."""
    errors = validate(rb, RULEBOOK_SCHEMA)
    if errors:
        return errors
    for a in rb["actions"]:
        if a["name"] in FATE_ACTIONS and a["resolves_by"] != "vote":
            errors.append(f"$.actions: {a['name']} changes another character's fate and must resolve by vote")
    missing = [f for f in REQUIRED_FORBIDDEN if f not in rb["forbidden"]]
    if missing:
        errors.append(f"$.forbidden: must include {', '.join(missing)}")
    if rb["cast"]["max_per_owner"] > rb["cast"]["max_cast"]:
        errors.append("$.cast: max_per_owner exceeds max_cast")
    return errors


def rulebook_hash(rb):
    """The world's rules_hash: SHA-256 of the canonical rulebook."""
    return "sha256:" + sha256_hex(canonical(rb))


def turn_order(rb, character_ids, episode, nonce=b""):
    """Speaking order for an episode.

    fixed: sorted by id. rotating: shifted by one each episode.
    shuffled_committed: ordered by SHA-256(nonce || episode || id), so the
    operator cannot pick the order after the fact once the nonce is committed.
    """
    ids = sorted(character_ids)
    mode = rb["loop"]["turn_order"]
    if mode == "fixed" or not ids:
        return ids
    if mode == "rotating":
        k = episode % len(ids)
        return ids[k:] + ids[:k]
    return sorted(ids, key=lambda c: hashlib.sha256(nonce + str(episode).encode() + c.encode()).hexdigest())


def character_context(rb, world, character_id, scene):
    """Everything one character may know when it speaks, and nothing else.

    Canon, the scene, its own traits and recent memories, and its own secrets
    if the world has secrets. Never another character's memories or secrets.
    """
    me = world["cast"][character_id]
    n = rb["knowledge"]["memory_size"]
    return {
        "character_id": character_id,
        "traits": list(me["traits"]),
        "scene": scene["text"],
        "canon": list(world["canon"]),
        "memories": list(me.get("memories", []))[-n:] if n else [],
        "secrets": list(me.get("secrets", [])) if rb["knowledge"].get("secrets") else [],
    }


def _beat(world_id, episode, seq, kind, outputs=(), **extra):
    beat = {"schema": "darnit.beat/0.1", "beat_id": f"bt_{world_id}_{episode}_{seq}", "world_id": world_id,
            "episode": episode, "seq": seq, "kind": kind, "outputs": list(outputs)}
    beat.update(extra)
    return beat


def run_episode(rb, world, scene, schedule, write, decide, nonce=b""):
    """Run one episode: setup, turns, vote, decision, canon. Returns (beats, world_after).

    - `scene`: {"text", "decision": {"question", "branches": {choice: {"id", "exits": [ids], "canon": text}}}}
    - `schedule`: the committed voice schedule {character_id: [model, version]} (DIP-0010 §4).
    - `write(context)`: returns a character's line. In production a model call; it only
      ever sees `character_context`.
    - `decide(question, branches)`: returns {"choice", "result_ref"} from a closed binding
      study. People decide; nothing in this loop picks a branch itself.
    `world` is {"world_id", "episode", "cast": {id: {"status", "owner", "traits",
    "memories", "secrets"}}, "canon": [text]} and is not changed in place.
    """
    errs = rulebook_errors(rb)
    if errs:
        raise RuleViolation(errs[0])
    wid, ep = world["world_id"], world["episode"]
    cast = {cid: dict(c, memories=list(c.get("memories", []))) for cid, c in world["cast"].items()}
    beats = [_beat(wid, ep, 0, "scene", note=scene["text"])]

    speakers = [c for c, v in cast.items() if v["status"] == "active"
                or (v["status"] == "ghost" and rb["loop"].get("ghosts_speak"))]
    seq = 1
    for cid in turn_order(rb, speakers, ep, nonce):
        if cid not in schedule:
            raise RuleViolation(f"{cid} has no committed voice")
        model, version = schedule[cid]
        ctx = character_context(rb, {"cast": cast, "canon": world["canon"]}, cid, scene)
        for _ in range(rb["loop"]["lines_per_turn"]):
            text = write(ctx)
            beats.append(_beat(wid, ep, seq, "line", [{
                "slot": "A", "model": model, "version": version, "character_id": cid,
                "output_hash": content_hash(text), "authorship": "generated"}], characters=[cid]))
            seq += 1

    decision = scene["decision"]
    for choice, branch in decision["branches"].items():
        exits = branch.get("exits", [])
        if len(exits) > rb["stakes"]["max_exits_per_episode"]:
            raise RuleViolation(f"branch {choice} removes {len(exits)} characters; the rulebook allows "
                                f"{rb['stakes']['max_exits_per_episode']} per episode")
        for cid in exits:
            if cast.get(cid, {}).get("status") != "active":
                raise RuleViolation(f"branch {choice} removes {cid}, who is not an active character")
    outcome = decide(decision["question"], decision["branches"])
    branch = decision["branches"].get(outcome.get("choice"))
    if branch is None or not str(outcome.get("result_ref", "")).startswith("sha256:"):
        raise RuleViolation("a decision needs a branch from the study and the signed result's hash")
    beats.append(_beat(wid, ep, seq, "decision", result_ref=outcome["result_ref"], branch_id=branch["id"]))
    seq += 1

    for cid in branch.get("exits", []):
        cast[cid]["status"] = rb["stakes"]["after_exit"]
    canon_line = branch.get("canon", branch["id"])
    canon = list(world["canon"]) + [canon_line]
    for c in cast.values():
        if c["status"] == "active":
            c["memories"].append(canon_line)
    beats.append(_beat(wid, ep, seq, "scene", note=canon_line, canon=True))
    return beats, {"world_id": wid, "episode": ep + 1, "cast": cast, "canon": canon}


# --- Forks (DIP-0011 §5) --------------------------------------------------------

def _merge(base, changes):
    out = dict(base)
    for k, v in changes.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def fork_rulebook(parent, world_id, changes=None, title=None):
    """Start a new world from an existing one.

    The child records the parent's world_id, version and rules_hash, starts at
    version 1, and applies `changes` (a partial rulebook, merged key by key).
    With no changes it is an exact copy of the rules, which is how a researcher
    reproduces a world. The rules no world may waive still apply to the child.
    """
    errs = rulebook_errors(parent)
    if errs:
        raise RuleViolation(f"parent rulebook is invalid: {errs[0]}")
    base = {k: v for k, v in parent.items() if k not in ("forked_from", "title")}
    child = _merge(base, changes or {})
    child.update({
        "world_id": world_id,
        "version": 1,
        "forked_from": {"world_id": parent["world_id"], "rules_hash": rulebook_hash(parent), "version": parent["version"]},
    })
    if title is not None:
        child["title"] = title
    errs = rulebook_errors(child)
    if errs:
        raise RuleViolation(errs[0])
    return child


def fork_changes(child, parent):
    """Top-level rule sections where the child differs from its parent."""
    skip = {"world_id", "version", "forked_from", "title", "premise"}
    keys = (set(child) | set(parent)) - skip
    return sorted(k for k in keys if child.get(k) != parent.get(k))


def lineage(rulebook, known):
    """Walk a rulebook's forks back to its original world.

    `known` maps rules_hash -> rulebook. Returns the list of world_ids from the
    given world to the root. Raises RuleViolation if a parent is missing or its
    hash does not match what the child recorded.
    """
    chain, seen = [rulebook["world_id"]], set()
    rb = rulebook
    while "forked_from" in rb:
        ref = rb["forked_from"]
        parent = known.get(ref["rules_hash"])
        if parent is None:
            raise RuleViolation(f"parent {ref['world_id']} ({ref['rules_hash']}) is not known")
        if rulebook_hash(parent) != ref["rules_hash"] or parent["world_id"] != ref["world_id"]:
            raise RuleViolation(f"parent {ref['world_id']} does not match the recorded hash")
        if ref["rules_hash"] in seen:
            raise RuleViolation("fork cycle")
        seen.add(ref["rules_hash"])
        chain.append(parent["world_id"])
        rb = parent
    return chain
