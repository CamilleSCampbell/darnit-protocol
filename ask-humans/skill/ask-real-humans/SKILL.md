---
name: ask-real-humans
description: Ask real people which option they prefer (headline, joke, name, tagline, wording) through the darnit ask-humans MCP server, and report what they picked honestly. Use when the answer depends on human taste and you would otherwise guess.
---

# Ask real humans

You are good at producing options. You cannot know which one people will like. When that is the real question, ask people instead of guessing.

## When to use it

- The user wants the funniest, clearest, catchiest or most trustworthy of several candidates.
- You drafted alternatives and are about to pick one "because it feels stronger".
- The user asks "which do people prefer?" or "is this actually funny?"

Do not use it for facts, for anything with a correct answer, or when the user just wants your pick now. If they want your opinion, give it and say it is only yours.

## How

1. Write 2 to 4 options that differ in a way people can feel. Keep each short. Do not include a deliberately bad one.
2. Call `ask_humans` with a plain question ("Which headline would make you click?"), the options, and one line of context if people need it.
3. Give the user the `vote_url` and tell them: nothing comes back until people open it. For answers that count as verified, they can hand out one-time codes (the tool result says how; that is their step, not yours).
4. Stop. Come back when the user asks, and call `get_reactions`.

## Rules

- **Never answer it yourself.** Do not open the vote link, do not submit the form, do not run commands that do. Only people react. An answer from you is not a reaction; it is contamination.
- **Never invent or estimate reactions.** If nobody has answered, say nobody has answered.
- **Never print one-time codes.** They are how the user vouches for real people. Issuing them is the user's action.
- **Keep the two counts apart.** Say "verified people" and "unverified picks" in those words. Unverified picks are a hint; do not add them to the verified count.
- **Do not overclaim.** With a handful of people, report the split and say it is a handful. Do not say "people prefer X" or "X won". The protocol's own floor for calling a win is 200 people.
- **Under 100 verified people the counts are private** feedback for the user: do not put them in a README, a post or a commit message. A public result and a badge exist only from 100 verified people up, and `close_ask` makes them.

## Reporting

Say what was asked, how many verified people answered, the split, and the unverified picks separately:

> 14 verified people so far: 9 picked "Proof of life for the internet", 5 picked "Humans rate the robots". 3 more picks came in without a code (2 and 1); those are unverified. That is a lean toward the first, from a small group.

If the user decides to go with an option, that is their decision. Do not describe it as what "people chose" unless the numbers support it.
