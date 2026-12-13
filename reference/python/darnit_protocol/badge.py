"""The human-checked badge (DIP-0009).

A badge is a picture of one public signed result: "human-checked | 214 verified
humans". It links to the result file, which anyone can check against the
operator's record. A badge is only ever made from a result that is public,
which the spec allows from 100 distinct verified raters up. It never names a
winner.
"""
from html import escape

from .results import PRIVACY_FLOOR

LEFT_COLOR = "#24292f"
RIGHT_COLOR = "#b5179e"
DEFAULT_LABEL = "human-checked"

# Rough Verdana 11px advance widths, enough to size the badge; textLength pins the rendering.
_NARROW, _WIDE = set("ijl.,:;|!'· "), set("mwMW@")


def _width(text):
    return sum(3.6 if ch in _NARROW else 9.6 if ch in _WIDE else 6.7 for ch in text)


def badge_parts(result):
    """(label, message) for a public result. Raises ValueError for anything else."""
    if result.get("visibility") != "public" or result["raters"]["distinct"] < PRIVACY_FLOOR:
        raise ValueError(f"a badge needs a public result: at least {PRIVACY_FLOOR} distinct verified raters")
    if result["raters"]["min_tier"] < 1:
        raise ValueError("a badge needs verified raters (tier 1 or above)")
    return result.get("label", DEFAULT_LABEL), f"{result['raters']['distinct']:,} verified humans · darnit"


def shields_endpoint(result):
    """JSON for shields.io's endpoint badge: https://img.shields.io/endpoint?url=<this file's URL>."""
    label, message = badge_parts(result)
    return {"schemaVersion": 1, "label": label, "message": message, "color": RIGHT_COLOR.lstrip("#"), "labelColor": LEFT_COLOR.lstrip("#")}


def badge_svg(result):
    label, message = badge_parts(result)
    lw, mw = round(_width(label)) + 12, round(_width(message)) + 12
    total = lw + mw
    alt = escape(f"{label}: {message}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" role="img" aria-label="{alt}">'
        f"<title>{alt}</title>"
        f'<clipPath id="r"><rect width="{total}" height="20" rx="3"/></clipPath>'
        f'<g clip-path="url(#r)"><rect width="{lw}" height="20" fill="{LEFT_COLOR}"/>'
        f'<rect x="{lw}" width="{mw}" height="20" fill="{RIGHT_COLOR}"/></g>'
        f'<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">'
        f'<text x="{lw / 2}" y="14" textLength="{lw - 12}">{escape(label)}</text>'
        f'<text x="{lw + mw / 2}" y="14" textLength="{mw - 12}">{escape(message)}</text></g></svg>\n'
    )


def readme_snippet(result, badge_path="darnit-badge.svg", result_path="darnit-result.json"):
    label, message = badge_parts(result)
    return f"[![{label}: {message}]({badge_path})]({result_path})"
