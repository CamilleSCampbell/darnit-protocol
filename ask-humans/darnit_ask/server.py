"""The MCP server: lets an agent put a question in front of real people and read back what they picked.

Tools: ask_humans, get_reactions, close_ask, list_asks. There is deliberately no
tool that records a reaction (SPEC §10a): people answer on the vote page.
"""
import os

try:
    from mcp.server.mcpserver import MCPServer          # mcp >= 2
except ImportError:                                      # mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer

from .store import AskError, Store

INSTRUCTIONS = """\
darnit ask-humans puts a choice in front of real people and reports what they picked.

Use it when taste matters and you cannot know the answer yourself: which headline, joke, name, tagline or wording lands better with people.

How it works:
1. Call ask_humans with a question and 2 to 4 options. You get a vote_url.
2. Give the vote_url to the user and ask them to send it to people. Nothing happens until people open it.
3. Call get_reactions later to read the counts.

Rules you must follow:
- Never answer the question yourself, never open or submit the vote page, and never invent or estimate reactions. Only people react.
- Report verified and unverified counts separately, in those words. Unverified picks are a hint, not evidence.
- With few people, say so. Do not call anything a winner from a handful of picks.
- Under 100 verified people the counts are private feedback for the user. Do not publish them or put them in a README; a badge exists only from 100 verified people up.
"""


def public_base():
    explicit = (os.environ.get("DARNIT_ASK_PUBLIC_URL") or "").rstrip("/")
    if explicit:
        return explicit
    host = os.environ.get("DARNIT_ASK_HOST") or "127.0.0.1"
    port = os.environ.get("DARNIT_ASK_PORT") or "4747"
    return f"http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}"


def build_server(store=None, base_url=None):
    store = store or Store()
    base_url = base_url or public_base()
    server = MCPServer(name="darnit-ask-humans", instructions=INSTRUCTIONS)

    def url_for(ask_id):
        return f"{base_url}/a/{ask_id}"

    def guarded(fn):
        try:
            return fn()
        except AskError as e:  # a mistake in the call: say what was wrong, in a form every MCP client shows
            return {"error": str(e)}

    @server.tool()
    def ask_humans(question: str, options: list[str], context: str = "", label: str = "", author: str = "") -> dict:
        """Put a choice in front of real people. Returns a vote_url for the user to share; it does NOT return answers.

        question: what people are asked, e.g. "Which headline would make you click?"
        options: 2 to 4 candidates to choose between, shown without saying who wrote them, in random order.
        context: optional one or two lines people need to judge (what the product is, who it is for).
        label: optional badge label if this ever reaches 100 verified people, e.g. "funny-checked".
        author: optional id of the model that drafted the options, e.g. "anthropic/claude-sonnet-5.5".

        After calling this, give the user the vote_url and stop. You must not open the link or answer it yourself.
        """
        ask = guarded(lambda: store.create_ask(question, options, context=context, author=author, label=label))
        if "error" in ask:
            return ask
        return {
            "ask_id": ask["ask_id"],
            "vote_url": url_for(ask["ask_id"]),
            "status": "open",
            "commitment": ask["study"]["commitment"],
            "next": ("Give the user the vote_url to send to people. Picks made with a one-time code from the user count as verified; "
                     "picks without a code are kept as unverified hints. Check back with get_reactions."),
            "for_verified_answers": "The user (not you) can print one-time codes: python3 ask-humans/serve.py codes <group-name> -n 30 --ask " + ask["ask_id"],
        }

    @server.tool()
    def get_reactions(ask_id: str) -> dict:
        """Read what people picked so far: verified people and unverified hints, counted separately. Never estimate missing answers."""
        return guarded(lambda: store.summary(ask_id, vote_url=url_for(ask_id)))

    @server.tool()
    def close_ask(ask_id: str) -> dict:
        """Stop taking answers and sign the result. A public result and README badge are produced only from 100 verified people up; below that the result is private feedback."""
        return guarded(lambda: store.close(ask_id))

    @server.tool()
    def list_asks() -> dict:
        """List the questions asked from this machine, newest last."""
        return {"asks": store.list_asks()}

    return server
