"""ask-humans command line.

  serve                       run the MCP server (stdio) and the vote page   [default]
  web                         run only the vote page, until stopped
  ask QUESTION OPT OPT [...]  ask from the terminal instead of through an agent
  codes GROUP -n N [--ask ID] print N one-time codes for a known group (a class, a team)
  status [ASK_ID]             show counts
  close ASK_ID                stop taking answers and sign the result

Settings (environment): DARNIT_ASK_HOME (default ~/.darnit-ask), DARNIT_ASK_HOST (127.0.0.1),
DARNIT_ASK_PORT (4747), DARNIT_ASK_PUBLIC_URL (the address people will use, if not localhost).
"""
import argparse
import json
import os
import sys
import time

from . import web
from .store import AskError, Store


def _serve_web(store, announce=sys.stderr):
    host = os.environ.get("DARNIT_ASK_HOST") or "127.0.0.1"
    port = int(os.environ.get("DARNIT_ASK_PORT") or 4747)
    httpd = web.start(store, host, port)
    print(f"darnit ask-humans: vote page {'on' if httpd else 'already running on'} http://{host}:{port}", file=announce)
    return httpd


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ask-humans", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("serve")
    sub.add_parser("web")
    p = sub.add_parser("ask"); p.add_argument("question"); p.add_argument("options", nargs="+"); p.add_argument("--context", default=""); p.add_argument("--label", default="")
    p = sub.add_parser("codes"); p.add_argument("group"); p.add_argument("-n", type=int, default=10); p.add_argument("--ask")
    p = sub.add_parser("status"); p.add_argument("ask_id", nargs="?")
    p = sub.add_parser("close"); p.add_argument("ask_id")
    a = ap.parse_args(argv)
    cmd = a.cmd or "serve"

    from .server import public_base  # imported late so the plain commands work without the mcp package
    store = Store()
    try:
        if cmd == "serve":
            from .server import build_server
            _serve_web(store)
            build_server(store).run("stdio")
        elif cmd == "web":
            if not _serve_web(store, announce=sys.stdout):
                return 1
            while True:
                time.sleep(3600)
        elif cmd == "ask":
            ask = store.create_ask(a.question, a.options, context=a.context, label=a.label)
            print(f"{public_base()}/a/{ask['ask_id']}")
        elif cmd == "codes":
            if a.ask:
                store.get_ask(a.ask)
            for code in store.issue_codes(a.group, a.n):
                print(f"{public_base()}/a/{a.ask}?code={code}" if a.ask else code)
        elif cmd == "status":
            ids = [a.ask_id] if a.ask_id else [x["ask_id"] for x in store.list_asks()]
            for ask_id in ids:
                print(json.dumps(store.summary(ask_id, vote_url=f"{public_base()}/a/{ask_id}"), indent=2, ensure_ascii=False))
        elif cmd == "close":
            print(json.dumps(store.close(a.ask_id), indent=2, ensure_ascii=False))
    except AskError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
