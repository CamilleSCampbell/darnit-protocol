# Stress-testing the v0.1 rules (simulation, 2026-12-10)

The unit tests check that the code follows the spec. These simulations check whether the spec's **numbers** are sensible. They use made-up data under stated assumptions, so they set working defaults, not final answers. Every default here should be re-checked on real reactions from darnit's games and Prolific panels.

Tables: `research/simulations/*.csv`.

## 1. The "too fast" cutoff

**Question.** How many honest people get flagged, and how many bots get caught, if a reaction is flagged when it comes faster than reading the stimulus at *k* times the rater's reading speed?

**Assumptions (my picks).** Reading speed varies around a median of 238 words per minute (spread: log-SD 0.25). The rater's measured speed has 15% error. 15% of people skim at 2 to 4 times their normal speed. After reading, people take about 1.2 s to decide. Naive bots answer in 0.2 to 1.5 s; "delay bots" wait 3 to 8 s whatever the length. 200,000 simulated reactions per setting.

| Stimulus | k | Humans flagged | Skimmers flagged | Naive bots caught | Delay bots caught |
| --- | --- | --- | --- | --- | --- |
| 20 words | 2 | 4.2% | 28.1% | 100% | 0% |
| 20 words | 3 | 0.3% | 1.9% | 100% | 0% |
| 60 words | 2 | 10.9% | 72.3% | 100% | 91.3% |
| 60 words | 3 | 2.4% | 15.9% | 100% | 41.0% |
| 120 words | 2 | 12.7% | 84.6% | 100% | 100% |
| 120 words | 3 | 4.4% | 28.9% | 100% | 100% |

**Finding.** The draft's k = 2 flagged about 11 to 13% of honest people on 60 to 120-word stimuli, mostly skimmers. k = 3 cuts that to 2 to 4% and still catches every naive bot. Timing alone never catches a bot that waits long enough, so it has to work together with attention items, calibration items and per-person modelling.

**Change made.** `t_min` now uses k = 3. Too-fast reactions stay `FLAG` (kept, not scored), never `REJECT`, because skimmers are real people.

## 2. What 100 raters can detect

**Question.** Is the 100-rater floor in §9 enough to call a head-to-head result?

| Raters | Reactions each | Within-rater correlation | 95% CI ± | Smallest win rate detectable (80% power) | Power if true win rate is 60% |
| --- | --- | --- | --- | --- | --- |
| 100 | 1 | 0 | 0.098 | 64.0% | 54.6% |
| 100 | 10 | 0.1 | 0.043 | 56.1% | 99.3% |
| 200 | 1 | 0 | 0.069 | 59.9% | 82.0% |
| 500 | 1 | 0 | 0.044 | 56.3% | 99.6% |
| 1000 | 1 | 0 | 0.031 | 54.4% | 100% |

**Finding.** 100 raters is a sound **privacy** floor but a weak **evidence** floor. With one reaction each, only a lopsided result (about 64/36) is reliably detectable. Ten reactions each from the same 100 people helps a lot, but only if responses from one person are not too correlated (0.1 assumed here).

**Change made.** New SPEC §10: no published head-to-head win from fewer than 200 distinct raters, and the 100-rater rule is labelled a privacy floor, not a sample-size rule.

## 3. How cheap is it to flip a result with fake accounts?

**Question.** Model A truly beats model B. How many fake votes for B, and how many fake accounts, does it take to flip the observed result?

**Assumptions.** Fake accounts have already reached tier 1. Detection catches 0%, 50% or 80% of fake votes. Under the draft rule, an account may react once per prompt, and a battery has 50 prompts.

| Honest votes | A's true win rate | Fake votes needed | Accounts needed, 50 votes each, no detection | 5 votes each, no detection | 5 votes each, 80% detected |
| --- | --- | --- | --- | --- | --- |
| 2,000 | 55% | 200 (9.1% of votes) | 4 | 40 | 201 |
| 2,000 | 60% | 404 (16.8%) | 9 | 81 | 405 |
| 10,000 | 55% | 1,020 (9.3%) | 21 | 204 | 1,021 |

**Finding.** This was the biggest hole in the draft. Because the duplicate rule is per prompt, one fake account could vote on every prompt in a battery: **four accounts could flip a close 2,000-vote matchup.** Capping each account's reactions in a study raises the cost tenfold or more, and detection multiplies it again. Cost scales with the number of *accounts*, which is what verification tiers make expensive.

**Change made.** New optional study field `max_reactions_per_rater`, checked in `APPLY` (`REJECT RATER_CAP_REACHED`), with 20 or fewer recommended for public leaderboards. A complementary step for the scoring package (not yet built): weight raters equally, so heavy players cannot dominate a pair even within the cap.

## 4. How many reactions to get the ranking right

**Question.** With 10 models whose neighbours differ by about 55/45 head-to-head, how often does a Bradley-Terry fit recover the true order?

| Reactions | Top model correct | Rank correlation | Neighbouring pairs in right order |
| --- | --- | --- | --- |
| 500 | 70.0% | 0.954 | 76.4% |
| 1,000 | 81.3% | 0.978 | 83.9% |
| 2,000 | 89.7% | 0.991 | 92.1% |
| 5,000 | 98.3% | 0.998 | 98.4% |
| 10,000 | 99.7% | 1.000 | 99.9% |

(300 simulated leaderboards per row; reactions spread evenly over all pairs.)

**Finding.** The overall order is right early, but naming the single best model among close rivals needs thousands of reactions: at 1,000 it is wrong about one time in five.

**Change made.** New SPEC §10: leaderboards show rank ranges, and no single "#1" from fewer than about 5,000 reactions when the top models are close.

## Limits

- All four studies use synthetic data. The assumptions (skim rate, reading-speed spread, within-rater correlation, detection rates, model gaps) are guesses that real data should replace.
- The privacy side of the 100-rater rule (re-identification risk) was not simulated.
- Ranking recovery assumes evenly spread pairs; darnit's real matchmaking will differ.

## Next test on real data

Export real reactions from the games and Prolific studies, run each through `APPLY`, and compare: how many are flagged as too fast, how many accounts hit the rater cap, and whether free-crowd rankings match the paid panel's.
