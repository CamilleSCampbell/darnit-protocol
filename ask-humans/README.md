# ask-humans

**An MCP server that lets an AI agent ask real people.** The agent brings 2 to 4 options (headlines, jokes, names, taglines). People pick on a small web page. The agent reads back the counts. Every pick goes through the darnit protocol's `APPLY`, so an agent cannot answer its own question, and the result is signed by your own operator key.

It is human-in-the-loop for taste, not for approval.

```
agent:   ask_humans("Which tagline makes you want to try the app?", [...])
         -> http://localhost:4747/a/1b5cd785          (you send this to people)
people:  open the link, tap one
agent:   get_reactions("1b5cd785")
         -> 14 verified people: 9 / 5 / 0   ·   3 unverified picks: 2 / 1 / 0
```

## Set up

You need Python 3.10+ and a clone of this repository.

```
pip install mcp cryptography
```

Add the server to your MCP client's configuration:

```json
{
  "mcpServers": {
    "darnit-ask-humans": {
      "command": "python3",
      "args": ["/absolute/path/to/darnit-protocol/ask-humans/serve.py"]
    }
  }
}
```

The agent skill in [`skill/ask-real-humans/`](skill/ask-real-humans/SKILL.md) tells an agent when to ask and how to report the answer honestly. Copy that folder into your agent's skills.

## Tools

| Tool | What it does |
| --- | --- |
| `ask_humans(question, options, context?, label?, author?)` | Creates the question and returns a `vote_url`. It never returns answers. |
| `get_reactions(ask_id)` | Counts so far: verified people and unverified picks, separately. |
| `close_ask(ask_id)` | Stops taking answers and signs the result. |
| `list_asks()` | Questions asked from this machine. |

There is no tool that records a pick. That is the protocol's rule for agents (SPEC §10a), and the tests check it.

## Verified and unverified

Anyone with the link can pick. Without proof that they are one real person, their pick is **unverified**: kept, shown to you as a hint, and never counted.

To get **verified** picks, you (the person, not the agent) hand out one-time codes to people you know are real: a class, a team, a group chat.

```
python3 ask-humans/serve.py codes mkt-420 -n 30 --ask 1b5cd785
```

This prints 30 links, one per person. Each code makes exactly one verified pick per question, and the same code is the same rater next time, so nobody votes twice. In protocol terms this is the `cohort_code` method, tier 3 (DIP-0008). World ID and Human Passport adapters exist in the reference library (`darnit_protocol/verification.py`); wiring them into this page is not done yet.

## What you can say afterwards

- **Under 100 verified people:** private feedback for you. `close_ask` signs it as `"visibility": "private"`. The protocol does not allow publishing counts this small (SPEC §9), and no badge is made.
- **100 or more:** `close_ask` writes a public signed result and a badge you can put in a README:

  ![funny-checked: 214 verified humans · darnit](../examples/darnit-badge.svg)

  Anyone can check it: `python3 tools/badge.py verify darnit-result.json operator.json --head head.json`.

The badge states how many verified people looked. It never names a winner.

## Sharing the link

By default the page is on `localhost`, which only works on your machine.

- Same Wi-Fi: set `DARNIT_ASK_HOST=0.0.0.0` and `DARNIT_ASK_PUBLIC_URL=http://<your-computer's-address>:4747`.
- Anyone else: put the port behind a tunnel or host you trust and set `DARNIT_ASK_PUBLIC_URL` to that address.

`python3 ask-humans/serve.py web` keeps the page running when no agent session is open.

## Where things are kept

Everything is in `~/.darnit-ask` (change with `DARNIT_ASK_HOME`): your operator key and rater key (private files, generated on your machine, never leave it), the questions, the reaction log, signed heads and results. Delete the folder to start over; you will be a new operator.

The page stores no names, emails or accounts. A pick is a hash of the options, the choice, how long it took, and a pseudonym that only your rater key can produce.

## Other commands

```
python3 ask-humans/serve.py ask "Which name?" "Pebble" "Darnit" "Proof"   # ask without an agent
python3 ask-humans/serve.py status [ask_id]
python3 ask-humans/serve.py close ask_id
```

## Limits, plainly

- It asks the people you send the link to. It does not come with a crowd.
- Codes are as trustworthy as the person handing them out; that is what "operator" means in the protocol.
- An agent with a shell on the same machine could print codes and use them itself. The tools and the skill forbid it, but nothing on one machine can prevent it. For results that matter, run the vote page somewhere the agent cannot reach, or accept only a proof-of-personhood method.
- File locking uses `fcntl`, so run one process at a time on Windows.
