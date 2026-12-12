"""ask-humans: the local operator, the vote page and the MCP server.

Every "person" here is a test stand-in writing to a temporary folder.
"""
import asyncio
import json
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "reference" / "python"))
sys.path.insert(0, str(ROOT / "ask-humans"))

from darnit_ask import web  # noqa: E402
from darnit_ask.store import AskError, Store, HAVE_CRYPTO  # noqa: E402
from darnit_protocol import validate_head, validate_operator, validate_result, validate_study, verify_commitment  # noqa: E402
from darnit_protocol import verification as ver  # noqa: E402
from darnit_protocol.results import verify_result  # noqa: E402

try:
    import mcp  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False

Q = "Which headline would make you click?"
OPTS = ["We asked 200 people which AI is funniest.", "The funniest AI, ranked by humans.", "AI comedy, judged blind."]
SLOW = 60000  # ms: comfortably past the reading-time floor


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(self.tmp.name, clock=lambda: "2026-12-11T12:00:00Z")
        self.ask = self.store.create_ask(Q, OPTS, context="For a newsletter about AI.", author="lab/model-1")
        self.id = self.ask["ask_id"]

    def vote(self, pick="A", code=None, session="s1", t_ms=SLOW, order=None):
        return self.store.submit_vote(self.id, order or [0, 1, 2], pick, t_ms, session, code=code)


class TestStore(Base):
    def test_ask_is_a_committed_valid_study(self):
        study = self.ask["study"]
        self.assertEqual(validate_study(study), [])
        self.assertEqual((study["min_verification_tier"], study["blind"], study["max_reactions_per_rater"], study["task_type"]), (1, True, 1, "rank"))
        self.assertTrue(verify_commitment(study["commitment"], self.ask["spec"], bytes.fromhex(self.ask["nonce_hex"])))
        self.assertEqual(self.store.create_ask(Q, OPTS[:2])["study"]["task_type"], "pairwise")

    def test_bad_asks(self):
        for q, opts in [("short", OPTS), (Q, OPTS[:1]), (Q, OPTS + ["d", "e"]), (Q, ["same", "same"]), (Q, ["a", ""])]:
            with self.assertRaises(AskError):
                self.store.create_ask(q, opts)
        with self.assertRaises(AskError):
            self.store.create_ask(Q, OPTS, label="best-ever")

    def test_pick_without_a_code_never_counts(self):
        out = self.vote(session="anon-1")
        self.assertEqual((out["outcome"], out["reason"], out["verified"], out["tier"]), ("QUARANTINE", "TIER_BELOW_MINIMUM", False, 0))
        s = self.store.summary(self.id)
        self.assertEqual((s["verified"]["humans"], s["unverified"]["count"]), (0, 1))
        self.assertEqual(s["unverified"]["picks"][0], {"option": OPTS[0], "picks": 1})
        self.assertEqual(self.vote(session="anon-1")["reason"], "DUPLICATE")   # one per browser

    def test_code_makes_a_verified_person_once(self):
        codes = self.store.issue_codes("mkt-420", 3)
        out = self.vote("B", code=codes[0], order=[2, 0, 1])        # shown order C,A,B: slot B is option index 0
        self.assertEqual((out["outcome"], out["verified"], out["tier"]), ("ACCEPT", True, 3))
        self.assertEqual(self.vote("A", code=codes[0], session="other-browser")["reason"], "DUPLICATE")
        self.vote("A", code=codes[1].lower().replace("-", " "))     # typed by hand; shown order A,B,C
        s = self.store.summary(self.id)
        self.assertEqual(s["verified"]["humans"], 2)
        self.assertEqual([p["picks"] for p in s["verified"]["picks"]], [2, 0, 0])
        self.assertEqual(s["verified"]["methods"], ["cohort_code"])
        self.assertFalse(s["can_be_public"])

    def test_codes_continue_and_unissued_or_foreign_codes_fail(self):
        first = self.store.issue_codes("mkt-420", 2)
        more = self.store.issue_codes("mkt-420", 2)
        self.assertEqual(len(set(first + more)), 4)
        not_issued = ver.cohort_code(self.store.rater_key, "mkt-420", 4)
        other_operator = ver.cohort_code(bytes(32), "mkt-420", 0)
        for bad in (not_issued, other_operator, "AAAA-BBBB-CCCCC"):
            with self.assertRaises(ver.VerificationError):
                self.vote(code=bad)
        self.assertEqual(self.store.summary(self.id)["unverified"]["count"], 0)  # a bad code records nothing at all

    def test_instant_click_is_flagged_and_not_counted(self):
        code = self.store.issue_codes("team", 1)[0]
        out = self.vote(code=code, t_ms=40)
        self.assertEqual((out["outcome"], out["reason"]), ("FLAG", "TOO_FAST"))
        s = self.store.summary(self.id)
        self.assertEqual((s["verified"]["humans"], s["flagged_too_fast"]), (0, 1))

    def test_votes_must_match_the_question(self):
        for order, pick in [([0, 1], "A"), ([0, 1, 1], "A"), ([0, 1, 2], "D"), ([0, 1, 2], "")]:
            with self.assertRaises(AskError):
                self.vote(pick, order=order)

    def test_state_survives_a_restart(self):
        codes = self.store.issue_codes("team", 2)
        self.vote(code=codes[0])
        again = Store(self.tmp.name)
        self.assertEqual(again.operator_id, self.store.operator_id)
        self.assertEqual(again.summary(self.id)["verified"]["humans"], 1)
        self.assertEqual(again.submit_vote(self.id, [0, 1, 2], "A", SLOW, "x", code=codes[0])["reason"], "DUPLICATE")

    def test_keys_are_private_files(self):
        for name in ("rater.key",) + (("operator.key",) if HAVE_CRYPTO else ()):
            self.assertEqual((Path(self.tmp.name) / name).stat().st_mode & 0o077, 0)
        self.assertNotIn(self.store.rater_key.hex(), json.dumps(self.store.record or {}))


@unittest.skipUnless(HAVE_CRYPTO, "needs the optional cryptography package")
class TestClose(Base):
    def test_small_result_is_signed_private_and_has_no_badge(self):
        for i, code in enumerate(self.store.issue_codes("team", 4)):
            self.vote("AB"[i % 2], code=code)
        out = self.store.close(self.id)
        folder = Path(out["folder"])
        self.assertEqual((out["visibility"], out["verified_humans"]), ("private", 4))
        self.assertNotIn("badge", out)
        self.assertFalse((folder / "darnit-badge.svg").exists())
        result, record, head = (json.loads((folder / n).read_text()) for n in ("darnit-result.json", "operator.json", "head.json"))
        self.assertEqual((validate_result(result), validate_operator(record), validate_head(head)), ([], [], []))
        self.assertEqual(verify_result(result, record, head), (True, "OK"))
        self.assertNotIn("hmac:", json.dumps(result))
        reveal = json.loads((folder / "reveal.json").read_text())
        self.assertTrue(verify_commitment(reveal["commitment"], reveal["spec"], bytes.fromhex(reveal["nonce_hex"])))
        self.assertEqual(self.vote(code=self.store.issue_codes("team", 1)[0])["reason"], "STUDY_NOT_LIVE")  # closed means closed

    def test_nothing_to_sign_without_verified_people(self):
        self.vote(session="anon")
        out = self.store.close(self.id)
        self.assertEqual(out["verified_humans"], 0)
        self.assertNotIn("folder", out)

    def test_hundred_verified_people_make_a_public_result_and_badge(self):
        ask = self.store.create_ask(Q, OPTS[:2], label="funny-checked")
        for i, code in enumerate(self.store.issue_codes("campus", 120)):
            out = self.store.submit_vote(ask["ask_id"], [0, 1], "A" if i % 3 else "B", SLOW, f"s{i}", code=code)
            self.assertEqual(out["outcome"], "ACCEPT")
        self.vote(code=self.store.issue_codes("team", 1)[0])   # another ask's reaction shares the batch
        self.assertTrue(self.store.summary(ask["ask_id"])["can_be_public"])
        out = self.store.close(ask["ask_id"])
        folder = Path(out["folder"])
        self.assertEqual(out["visibility"], "public")
        self.assertIn("120 verified humans", (folder / "darnit-badge.svg").read_text())
        self.assertEqual(json.loads((folder / "darnit-badge.json").read_text())["label"], "funny-checked")
        self.assertIn("funny-checked: 120 verified humans", out["readme_line"])
        check = subprocess.run([sys.executable, str(ROOT / "tools" / "badge.py"), "verify", str(folder / "darnit-result.json"),
                                str(folder / "operator.json"), "--head", str(folder / "head.json")], capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        head = json.loads((folder / "head.json").read_text())
        self.assertEqual((head["k"], head["n_k"]), (1, 121))
        # Closing the other ask later reuses the sealed batch instead of rewriting it.
        later = self.store.close(self.id)
        self.assertEqual(json.loads((Path(later["folder"]) / "head.json").read_text())["head_hex"], head["head_hex"])
        self.assertEqual(len(self.store._lines("heads.jsonl")), 1)


class TestVotePage(Base):
    def setUp(self):
        super().setUp()
        self.httpd = web.start(self.store, "127.0.0.1", 0)
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def get(self, path, cookie=None):
        req = urllib.request.Request(self.base + path, headers={"Cookie": cookie} if cookie else {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read().decode(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers

    def post(self, form, cookie=None):
        req = urllib.request.Request(f"{self.base}/a/{self.id}/vote", data=urllib.parse.urlencode(form).encode(),
                                     headers={"Cookie": cookie} if cookie else {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_page_shows_the_question_blind_and_escaped(self):
        nasty = self.store.create_ask('Is <script>alert(1)</script> "safe" & sound?', ["<b>yes</b>", "no & never"])
        status, page, headers = self.get(f"/a/{nasty['ask_id']}")
        self.assertEqual(status, 200)
        self.assertNotIn("<script>alert(1)", page)
        self.assertIn("&lt;script&gt;alert(1)", page)
        self.assertIn("&lt;b&gt;yes&lt;/b&gt;", page)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertNotIn("lab/model-1", self.get(f"/a/{self.id}")[1])   # who drafted the options is not shown

    def test_vote_flow(self):
        code = self.store.issue_codes("team", 1)[0]
        status, page = self.post({"order": "0,1,2", "pick": "A", "t_ms": SLOW}, cookie="darnit_s=" + "a" * 32)
        self.assertIn("unverified hint", page)
        status, page = self.post({"order": "0,1,2", "pick": "A", "t_ms": SLOW}, cookie="darnit_s=" + "a" * 32)
        self.assertIn("already answered", page)
        status, page = self.post({"order": "1,0,2", "pick": "B", "t_ms": SLOW, "code": code})
        self.assertIn("counts as one verified person", page)
        status, page = self.post({"order": "0,1,2", "pick": "A", "t_ms": SLOW, "code": "AAAA-BBBB-CCCCC"})
        self.assertEqual(status, 400)
        self.assertIn("not recognised", page)
        s = self.store.summary(self.id)
        self.assertEqual((s["verified"]["humans"], s["unverified"]["count"]), (1, 1))
        self.assertEqual(s["verified"]["picks"][0]["picks"], 1)        # order 1,0,2: slot B was option 0

    def test_bad_requests_record_nothing(self):
        self.assertEqual(self.post({"order": "0,1,2", "pick": "", "t_ms": SLOW})[0], 400)       # Enter in the code box
        self.assertEqual(self.post({"order": "0,1", "pick": "A", "t_ms": SLOW})[0], 400)
        self.assertEqual(self.post({"order": "x", "pick": "A"})[0], 400)
        self.assertEqual(self.post({"pick": "A" * 9000})[0], 400)
        self.assertEqual(self.get("/a/zzzzzzzz")[0], 404)
        self.assertEqual(self.get("/../../etc/passwd")[0], 404)
        s = self.store.summary(self.id)
        self.assertEqual((s["verified"]["humans"], s["unverified"]["count"], s["flagged_too_fast"]), (0, 0, 0))

    def test_closed_question_takes_no_answers(self):
        self.store.close(self.id)
        self.assertIn("closed", self.get(f"/a/{self.id}")[1])
        self.assertIn("closed", self.post({"order": "0,1,2", "pick": "A", "t_ms": SLOW})[1])


@unittest.skipUnless(HAVE_MCP, "needs the mcp package (pip install mcp)")
class TestMcpServer(Base):
    def run_client(self, fn):
        from mcp import Client
        from darnit_ask.server import build_server

        async def go():
            async with Client(build_server(self.store, "http://localhost:4747")) as client:
                return await fn(client)
        return asyncio.run(go())

    @staticmethod
    def data(res):
        sc = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)
        return sc if sc is not None else json.loads(res.content[0].text)

    def test_no_tool_can_create_a_reaction(self):
        tools = self.run_client(lambda c: c.list_tools()).tools
        self.assertEqual(sorted(t.name for t in tools), ["ask_humans", "close_ask", "get_reactions", "list_asks"])
        for t in tools:
            schema = json.dumps(getattr(t, "input_schema", None) or getattr(t, "inputSchema", {}))
            for word in ("pick", "vote", "code", "rater", "t_ms"):
                self.assertNotIn(f'"{word}"', schema, t.name)

    def test_ask_then_read(self):
        async def flow(client):
            ask = self.data(await client.call_tool("ask_humans", {"question": Q, "options": OPTS[:2], "context": "A newsletter."}))
            empty = self.data(await client.call_tool("get_reactions", {"ask_id": ask["ask_id"]}))
            code = self.store.issue_codes("team", 1)[0]                                   # the human operator's step
            self.store.submit_vote(ask["ask_id"], [0, 1], "A", SLOW, "s", code=code)     # a person on the vote page
            self.store.submit_vote(ask["ask_id"], [0, 1], "B", SLOW, "anon")
            after = self.data(await client.call_tool("get_reactions", {"ask_id": ask["ask_id"]}))
            bad = self.data(await client.call_tool("ask_humans", {"question": Q, "options": ["only one"]}))
            missing = self.data(await client.call_tool("get_reactions", {"ask_id": "nope"}))
            listed = self.data(await client.call_tool("list_asks", {}))
            return ask, empty, after, bad, missing, listed
        ask, empty, after, bad, missing, listed = self.run_client(flow)
        self.assertEqual(ask["vote_url"], f"http://localhost:4747/a/{ask['ask_id']}")
        self.assertRegex(ask["commitment"], r"^sha256:[0-9a-f]{64}$")
        self.assertIn("cannot answer for them", empty["next"])
        self.assertEqual((after["verified"]["humans"], after["unverified"]["count"]), (1, 1))
        self.assertIn("never report these as verified", after["unverified"]["note"])
        self.assertIn("error", bad)
        self.assertIn("error", missing)
        self.assertEqual(len(listed["asks"]), 2)


if __name__ == "__main__":
    unittest.main()
