"""Languages (DIP-0012): who may judge a joke in which language, and what counts.

Built from the first multilingual darnit study (RQ12, "Does AI humor survive
translation?", Dec 2026: Spanish, Ukrainian and Persian pilots). Four lessons
from it become rules here:

1. Judge a language with people whose first language it is. A rater's first
   language is a cohort label `lang:<code>`; an output's language is
   `outputs[].lang`. A reaction is language-matched when the rater holds every
   output's language.
2. Say how each output was made. `outputs[].made_as` is `native` (written in
   the language), `human_translated`, `machine_translated` or `literal`.
3. Don't let the same person rate fluency and funniness. In RQ12 the more
   fluent caption won 88% of non-English rounds, but the same raters scored
   both, so the two can't be told apart. `fluency_confounded` finds this.
4. Report a model's language gap: its win share in the base language minus its
   win share in every other language.

Standard library only.
"""
from collections import defaultdict

from .interop import MIN_GROUP_RATERS, bridging_scores

LANG_PREFIX = "lang:"
PER_LANGUAGE_FLOOR = 100          # SPEC §9 floor, applied to each language
MADE_AS = ("native", "human_translated", "machine_translated", "literal")
DECISION_SIGNALS = ("choice", "rank", "binary")
FLUENCY_SIGNAL = "fluency"


def rater_langs(reaction):
    """The rater's languages, from `lang:` cohort labels."""
    return {c[len(LANG_PREFIX):] for c in reaction["rater"].get("cohort", []) if c.startswith(LANG_PREFIX)}


def output_langs(reaction, study=None):
    """Language of each output: `outputs[].lang`, else the study's `attributes.lang`."""
    default = ((study or {}).get("attributes") or {}).get("lang")
    return [o.get("lang", default) for o in reaction["outputs"]]


def language_matched(reaction, study=None):
    """True when the rater holds every output's language (outputs with no language pass)."""
    held = rater_langs(reaction)
    return all(lang is None or lang in held for lang in output_langs(reaction, study))


def output_errors(reaction):
    """Problems with the language fields of a reaction's outputs."""
    errors = []
    for o in reaction["outputs"]:
        if "made_as" in o and o["made_as"] not in MADE_AS:
            errors.append(f"slot {o['slot']}: made_as must be one of {', '.join(MADE_AS)}")
        if "made_as" in o and "lang" not in o:
            errors.append(f"slot {o['slot']}: made_as needs lang")
        if o.get("lang") and "made_as" not in o:
            errors.append(f"slot {o['slot']}: lang needs made_as")
    return errors


def _decision(reaction):
    for s in reaction["signals"]:
        if s["type"] in DECISION_SIGNALS:
            value = s.get("value")
            return value[0] if isinstance(value, list) and value else value
    return None


def win_shares_by_lang(reactions, study=None, matched_only=True):
    """Pairwise win share per model per language: {model: {lang: {"wins", "games", "share"}}}.

    A round with no pick (a "meh") counts as a game for neither model, as in RQ12.
    With `matched_only`, rounds judged by someone outside the language are left out.
    """
    wins = defaultdict(lambda: defaultdict(int))
    games = defaultdict(lambda: defaultdict(int))
    for r in reactions:
        if r["task"]["type"] != "pairwise":
            continue
        if matched_only and not language_matched(r, study):
            continue
        picked = _decision(r)
        if picked is None:
            continue
        for o, lang in zip(r["outputs"], output_langs(r, study)):
            if lang is None:
                continue
            games[o["model"]][lang] += 1
            if o["slot"] == picked:
                wins[o["model"]][lang] += 1
    return {
        model: {lang: {"wins": wins[model][lang], "games": n, "share": wins[model][lang] / n} for lang, n in sorted(by.items())}
        for model, by in sorted(games.items())
    }


def language_gap(reactions, base="en", study=None, matched_only=True):
    """Per model: win share in `base`, win share in all other languages pooled, and the gap.

    A positive gap means the model is funnier in the base language than elsewhere.
    Models missing either side are left out.
    """
    out = {}
    for model, by_lang in win_shares_by_lang(reactions, study, matched_only).items():
        if base not in by_lang:
            continue
        other_w = sum(v["wins"] for lang, v in by_lang.items() if lang != base)
        other_n = sum(v["games"] for lang, v in by_lang.items() if lang != base)
        if not other_n:
            continue
        b = by_lang[base]["share"]
        o = other_w / other_n
        out[model] = {"base": b, "other": o, "gap": b - o, "games": by_lang[base]["games"] + other_n}
    return out


def travels(reactions, min_raters=MIN_GROUP_RATERS):
    """How well each model travels: its lowest win rate across first-language groups.

    The bridging score (SPEC §10a) with groups taken from `lang:` cohorts.
    """
    return bridging_scores(reactions, group_prefix=LANG_PREFIX, min_raters=min_raters)


def fluency_confounded(reactions):
    """Raters who gave both a fluency score and a funniness decision in the same study.

    Returns {study_id: number_of_such_raters}; empty means fluency and humor came
    from separate people.
    """
    seen = defaultdict(lambda: defaultdict(set))   # study -> rater -> kinds
    for r in reactions:
        kinds = seen[r.get("study_id", "")][r["rater"]["rater_hash"]]
        for s in r["signals"]:
            if s["type"] == FLUENCY_SIGNAL:
                kinds.add("fluency")
            elif s["type"] in DECISION_SIGNALS:
                kinds.add("decision")
    out = {}
    for study_id, by_rater in seen.items():
        n = sum(1 for k in by_rater.values() if k == {"fluency", "decision"})
        if n:
            out[study_id] = n
    return out


def language_floors(reactions, study=None, floor=PER_LANGUAGE_FLOOR):
    """Per output language: distinct language-matched raters, and whether a public claim may be made."""
    raters = defaultdict(set)
    for r in reactions:
        if not language_matched(r, study):
            continue
        for lang in set(output_langs(r, study)):
            if lang is not None:
                raters[lang].add(r["rater"]["rater_hash"])
    return {lang: {"raters": len(rs), "public": len(rs) >= floor} for lang, rs in sorted(raters.items())}
