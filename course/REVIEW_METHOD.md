# Reviewing a stopped or failed call

Every stopped, failed or early-exited call gets a full review before the next call. The review decides one thing first:
**was it a valid course setup that simply lost, or an analysis mistake?** Then it turns the answer into a rule.

Rules for honesty: the review may only say a course video or transcript was reviewed if it actually was. Otherwise cite the
written method (`course/METHODOLOGY.md`) by section. Never name the course instructor or the course.

## Checks (run all of them on the chart, closed candles only)
- Higher-timeframe bias at the time of the call: last BOS / MSF, protected and weak points.
- Swing failures (SFPs) around entry and stop; was the break a body close or a wick?
- Order blocks and FVGs: was the zone valid (imbalance, caused a BOS), already mitigated, nested, inducement in front of it?
- Premium / discount of the active impulse or range; where was EQ; was entry on the wrong side?
- How price returned to the zone (aggressive vs controlled), and what sat directly above/below ("as above, so below").
- Liquidity: which pools were swept, and in which order (stop before targets = the stop was in the pool).
- Stop placement vs the real protected swing; RR measured from the structural stop.
- Entry timing: session, weekend, news, how long the retest took, entry-timeframe flip before the stop.

## Template
```
### #N ASSET SIDE ENTRY (date, time with zone, session)
- Signal: entry / stop / TP1 / TP2, planned RR, setup label, reasoning as posted.
- Outcome: fill time, MAE, MFE (in R), exit, R, real fill vs the call.
- What price did: HTF bias, BOS/MSF, liquidity pools and sweeps, SFPs, OB/FVG, premium/discount, stop vs protected swing.
- Root cause: one of  valid setup that lost | wrong structure read | liquidity misread | poor entry | poor stop |
  bad timing | invalid setup. Include the evidence.
- Course rule (source): the rule and its section in METHODOLOGY.md; say whether a video/transcript was actually reviewed.
- Corrective action: the concrete rule added or changed in skills/btc-gold-setup-calls/RULES.md (or "none: valid loss").
```

## Promotion
- One line per closed call goes into the post-mortem list (setup, market, session, MFE/MAE, result, one lesson).
- The same mistake twice becomes a numbered hard rule in RULES.md.
- Re-rank setups weekly from the stats by setup, market and session, and say in the weekly scorecard what changed.

## Worked example (summary of a real review, BTC long, Oct 2026)
Long at a 3m break-retest after a 4h breakout and a 15m higher low. Stopped for -1R. Review: entry sat at ~68% of the active
impulse (premium), right after a single-candle aggressive rejection from the high with supply overhead; the stop sat under a
3m micro-low in the obvious stop pool about 180 above the real 15m protected low, which held. With the structural stop the
trade was only ~1.1R to TP1. The 3m flipped bearish 15-20 minutes before the stop. Root cause: **invalid setup plus poor stop
placement**, not a valid loss. Rules added: RULES.md 6 (RR from the protected low, never tighten to reach 2R), 7 (no longs
in premium / after aggressive rejection), 8 (exit on a 3m close back through the break).
