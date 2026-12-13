# Course: the trading method behind the desk

The BTC and gold calls, the autopilot setups (A, G, RIMC) and every call review on this desk come from one recorded
smart-money / market-structure trading course that the owner studied. The instructor and the course brand are kept
anonymous on purpose. Do not name them anywhere (posts, cards, files, commits).

| file | what it is |
|---|---|
| `STRATEGY_PLAYBOOK.md` | **The exact step-by-step decision procedure** the agent runs for every BTC/gold call: 4h bias, premium/discount, POI and liquidity, 15m agreement, models (break-retest, A, RIMC, G), 3m trigger, risk, stops, targets, management, checklist, publishing, self-review, cross-referenced to the desk rules 1-12. |
| `METHODOLOGY.md` | **Start here.** The full method in our own words: risk (Module 2), market structure (3), smart money: liquidity, FVGs, order blocks, chains, flip zones, breakers, inducement, zone scorecard (4), ranges: EQ, premium/discount, deviations, volume profile, Wyckoff taps, PO3, nested ranges (5), execution and order flow: RIMC, breaks in the chain, False First Break and Golden Zone, navigation, planning, time and confirmations (6), a live-planning example, the setup catalogue, trade management and the pre-call checklist. Section numbers in brackets point to the course lesson. |
| `../skills/btc-gold-setup-calls/RULES.md` | The 12 hard rules our own live calls added on top of the course (Oct 2026), with results by setup. |
| `REVIEW_METHOD.md` | How a stopped call is reviewed: valid setup that lost vs analysis mistake, the checks, the template, rule promotion. |
| `BACKTEST_REPORT.md` | The course rulebook coded and backtested on BTC and ETH 1m data (Feb 2022 to Oct 2026), 11,000+ configs, honest verdict. |
| `backtest/` | The backtest pipeline (data download, cache, grid, selection, final evaluation, tables) and the summary results. The engine itself is `../autopilot/course_engine/` (engine.py, setups.py, sim.py): copy those three files next to the pipeline to run it. |

Quick links for an agent: before a call, run the checklist in `METHODOLOGY.md` section 9, then `RULES.md`. After a stop,
follow `REVIEW_METHOD.md`. The skill that ties it together is `skills/btc-gold-setup-calls/SKILL.md`.

Not included here on purpose: course videos, audio, transcripts or the lesson-by-lesson study notes (it is a paid
third-party course). Only our own condensed method, rules, code and results are public.

Education and research only, not financial advice.
