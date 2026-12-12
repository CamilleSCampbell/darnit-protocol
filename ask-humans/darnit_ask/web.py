"""The vote page: where a person answers. Standard library HTTP server, no outside assets.

GET  /a/<ask_id>          the question, options in a fresh random order
POST /a/<ask_id>/vote     one pick (form-encoded)

The page is the only way a reaction is created. A pick with no code is kept as
unverified and never counted; a pick with a one-time code from the operator is
a verified, tier 3 reaction.
"""
import html
import json
import random
import re
import secrets
import threading
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from darnit_protocol import verification as ver

from .store import SLOTS, AskError

MAX_BODY = 8192

CSS = """
*{box-sizing:border-box}body{margin:0;font:17px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:#faf9f7;color:#1c1c1c}
main{max-width:640px;margin:0 auto;padding:28px 18px 48px}
.brand{font-weight:800;letter-spacing:-.02em;font-size:15px;color:#b5179e;text-decoration:none}
h1{font-size:26px;line-height:1.2;margin:18px 0 8px;letter-spacing:-.01em}
.ctx{color:#555;margin:0 0 18px;white-space:pre-wrap}
.hint{color:#555;font-size:15px;margin:0 0 14px}
button.opt{display:flex;gap:14px;align-items:flex-start;width:100%;text-align:left;font:inherit;color:inherit;background:#fff;border:2px solid #e4e1dc;border-radius:14px;padding:16px;margin:0 0 12px;cursor:pointer;white-space:pre-wrap}
button.opt:hover,button.opt:focus-visible{border-color:#b5179e;outline:none}
.slot{flex:none;width:30px;height:30px;border-radius:50%;background:#1c1c1c;color:#fff;font-weight:700;display:grid;place-items:center;font-size:15px}
.code{margin:22px 0 0;padding:14px 16px;background:#fff;border:1px solid #e4e1dc;border-radius:14px;font-size:15px}
.code input{font:inherit;padding:8px 10px;border:1px solid #bbb;border-radius:8px;width:100%;max-width:260px;margin-top:6px;text-transform:uppercase}
.fine{color:#666;font-size:13.5px;margin-top:22px}
.card{background:#fff;border:1px solid #e4e1dc;border-radius:14px;padding:18px;margin-top:18px}
.ok{color:#126b3a;font-weight:700}.warn{color:#8a4b00;font-weight:700}
@media (prefers-color-scheme:dark){body{background:#141414;color:#f1f1f1}button.opt,.code,.card{background:#1f1f1f;border-color:#3a3a3a}.ctx,.hint,.fine{color:#aaa}.slot{background:#f1f1f1;color:#141414}.brand{color:#f06ad8}.ok{color:#6fd49b}.warn{color:#f0b35a}.code input{background:#141414;color:#f1f1f1;border-color:#555}}
"""


def _page(title, body):
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<meta name=\"robots\" content=\"noindex\">"
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body><main>"
            "<a class=\"brand\" href=\"https://darnit.ai/lab\">darnit · ask real humans</a>"
            f"{body}</main></body></html>").encode("utf-8")


def vote_page(ask, order, code=""):
    e = html.escape
    buttons = "".join(
        f'<button class="opt" type="submit" name="pick" value="{SLOTS[i]}"><span class="slot">{SLOTS[i]}</span><span>{e(ask["options"][j])}</span></button>'
        for i, j in enumerate(order))
    ctx = f'<p class="ctx">{e(ask["context"])}</p>' if ask["context"] else ""
    body = (
        f'<h1>{e(ask["question"])}</h1>{ctx}<p class="hint">Tap the one you would pick.</p>'
        f'<form method="post" action="/a/{e(ask["ask_id"])}/vote">'
        f'<input type="hidden" name="order" value="{",".join(map(str, order))}"><input type="hidden" name="t_ms" value="0" id="t">'
        '<button type="submit" name="pick" value="" hidden tabindex="-1" aria-hidden="true"></button>'  # Enter in the code box must not pick option A
        f'{buttons}'
        f'<div class="code"><label>Have a one-time code? (optional)<br><input name="code" value="{e(code)}" autocomplete="off" placeholder="XXXX-XXXX-XXXXX"></label>'
        '<br><span class="hint">With a code your pick counts as a verified person. Without one it is passed on as an unverified hint.</span></div>'
        '</form>'
        '<p class="fine">Your pick is added to a count that goes to whoever asked. No name, email or account is stored. '
        'How long you took to choose is recorded, to filter out instant clicks. Only people answer here: AI agents are not allowed to.</p>'
        '<script>var s=performance.now();document.querySelector("form").addEventListener("submit",function(){document.getElementById("t").value=Math.round(performance.now()-s)})</script>'
    )
    return _page(ask["question"], body)


def message_page(title, cls, text, extra=""):
    return _page(title, f'<div class="card"><p class="{cls}">{html.escape(title)}</p><p>{html.escape(text)}</p>{extra}</div>')


def make_handler(store):
    class Handler(BaseHTTPRequestHandler):
        server_version = "darnit-ask"

        def log_message(self, *args):  # stdout belongs to MCP; stay quiet
            pass

        def _send(self, status, body, ctype="text/html; charset=utf-8", set_cookie=None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'self'; base-uri 'none'")
            if set_cookie:
                self.send_header("Set-Cookie", f"darnit_s={set_cookie}; Path=/; HttpOnly; SameSite=Lax; Max-Age=31536000")
            self.end_headers()
            self.wfile.write(body)

        def _session(self):
            jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
            token = jar["darnit_s"].value if "darnit_s" in jar else ""
            return (token, None) if re.fullmatch(r"[0-9a-f]{32}", token) else (secrets.token_hex(16),) * 2

        def _ask(self, ask_id):
            try:
                return store.get_ask(ask_id)
            except AskError:
                return None

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/healthz":
                return self._send(200, json.dumps({"ok": True, "service": "darnit-ask"}).encode(), "application/json")
            m = re.fullmatch(r"/a/([a-z0-9]{6,16})", url.path)
            ask = self._ask(m.group(1)) if m else None
            if not ask:
                return self._send(404, message_page("Not found", "warn", "This question does not exist. Check the link you were sent."))
            token, fresh = self._session()
            if ask["study"]["status"] != "live":
                return self._send(200, message_page("This question is closed", "warn", "It is no longer taking answers. Thanks for stopping by."), set_cookie=fresh)
            order = list(range(len(ask["options"])))
            random.shuffle(order)
            code = (parse_qs(url.query).get("code") or [""])[0][:32]
            self._send(200, vote_page(ask, order, code), set_cookie=fresh)

        def do_POST(self):
            m = re.fullmatch(r"/a/([a-z0-9]{6,16})/vote", urlparse(self.path).path)
            ask = self._ask(m.group(1)) if m else None
            if not ask:
                return self._send(404, message_page("Not found", "warn", "This question does not exist."))
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 < length <= MAX_BODY:
                return self._send(400, message_page("That did not work", "warn", "The form was empty or too large."))
            form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode("utf-8", "replace")).items()}
            token, fresh = self._session()
            back = f'<p><a href="/a/{html.escape(ask["ask_id"])}">Back to the question</a></p>'
            try:
                order = [int(x) for x in form.get("order", "").split(",")]
                t_ms = int(float(form.get("t_ms") or 0))
                out = store.submit_vote(ask["ask_id"], order, form.get("pick", ""), t_ms, token, code=form.get("code", "").strip() or None)
            except ver.VerificationError:
                return self._send(400, message_page("That code was not recognised", "warn",
                                                    "Nothing was recorded. Check the code and try again, or leave it empty.", back), set_cookie=fresh)
            except (AskError, ValueError):
                if not form.get("pick"):
                    return self._send(400, message_page("Pick one first", "warn", "Tap one of the options to answer.", back), set_cookie=fresh)
                return self._send(400, message_page("That did not work", "warn", "Nothing was recorded. Please go back and try again.", back), set_cookie=fresh)

            if out["outcome"] == "REJECT":
                text = {"DUPLICATE": "You have already answered this one. One pick per person.",
                        "RATER_CAP_REACHED": "You have already answered this one. One pick per person.",
                        "STUDY_NOT_LIVE": "This question is closed.",
                        "BUDGET_EXHAUSTED": "This question already has all the answers it asked for."}.get(out["reason"], "Nothing was recorded.")
                return self._send(200, message_page("Not recorded", "warn", text), set_cookie=fresh)
            if out["outcome"] == "FLAG":
                return self._send(200, message_page("Thanks. Your pick is in.", "ok", "It came in very quickly, so it may be set aside when the answers are counted."), set_cookie=fresh)
            if out["verified"]:
                return self._send(200, message_page("Thanks. Your pick is in.", "ok", "It counts as one verified person."), set_cookie=fresh)
            self._send(200, message_page("Thanks. Your pick is in.", "ok",
                                         "It was passed on as an unverified hint. If you were given a one-time code, go back and enter it so your pick counts.", back),
                       set_cookie=fresh)

    return Handler


def start(store, host="127.0.0.1", port=4747):
    """Start the vote page in a background thread. Returns the server, or None if the port is taken
    (another ask-humans process is already serving the same folder's questions)."""
    try:
        httpd = ThreadingHTTPServer((host, port), make_handler(store))
    except OSError:
        return None
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, name="darnit-ask-web", daemon=True).start()
    return httpd
