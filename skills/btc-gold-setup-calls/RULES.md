# Desk hard rules from our own calls (Oct 2026, live BTC and gold calls)

Checked before every new call, after the course checklist (`COURSE_METHOD.md`, same as `course/METHODOLOGY.md`).
Each rule came from a real closed call; the reference in brackets is the call number in the desk's own journal and the
course section it enforces. Add new rules the same way: when the same mistake shows up twice, promote it to a rule here.

1. **Favour break-retest entries.** Of everything the desk has called, a confirmed break followed by the first retest has
   the best record (5 filled, 4 wins, about +6.7R). Pullback (Model A) entries were weaker (5 filled, 2 wins). [#14, #15]
2. **No gold breakout longs in thin Asian hours** (00:00-06:00 Dubai / 20:00-02:00 UTC). [#13]
3. **Entries at the first retest level, not a deep pullback.** Limits set too far from price went unfilled 6 times. On a
   retest that has already printed its rejection wick, set the limit a little inside the rejection (about 10-15 on BTC)
   so the first retest fills. [#17]
4. **Act on runners at the 2R mark, not after the give-back.** When the runner first reaches about +2 to +3R, or the 4h
   stalls, tighten the runner stop or move it to breakeven then, before price returns to entry. Keep a fixed TP2 limit at
   the next liquidity beyond a fresh high. [#14, #19, #20; course 6.6]
5. **No shorts against a fresh higher-timeframe bounce.** Wait for the 4h close to confirm the breakdown. [#11]
6. **Never tighten the stop just to reach 2R.** Measure RR with the stop beyond the 15m protected low/high. If that gives
   under 2R, skip. A stop under a 3m micro-low just above the protected low sits in the obvious stop pool and gets swept.
   [#21; course 2.4, 3.6, 4.2, 4.11]
7. **No longs in premium of the active impulse or range, no shorts in discount, and no quick-flip entry right after an
   aggressive single-leg rejection** (wait for a pullback beyond EQ, a range/accumulation, or a close through the
   overhead zone). Exception: a short at or below the move midpoint after a failed 4h breakout (double top, or SFP above the
   high that closes back inside) plus a closed 3m break of the last higher low and a retest that holds, still 2R+ with the
   stop beyond the swing. Mirror for longs. [#21; course 5.2, 6.6, 6.7]
8. **After a fill, a 3m close back through the break level means de-risk or exit** (course early-exit rule). Don't wait
   for the stop. [#21; course 3.6]
9. **Armed retests: stop beyond the 15m protected swing plus a buffer** (about 0.05%, about 40 on BTC) beyond the obvious
   pool; if that drops TP1 under 2R, don't arm. Rule 7 exception entries must be strictly at or past the midpoint. No
   failed-breakout trades when the 4h is flipping back and forth inside a range narrower than about 1.5% (that is chop).
   Skip arming when a position is already open. [#23]
10. **A degraded break is not a break.** If the latest closed 4h already closed back inside the structure it broke, don't
    arm or post a continuation trade off a 3m break until a 4h close holds beyond the level again. Weekends and Asia hours
    (00:00-07:00 Dubai): A+ setups only, with a clean 4h hold. [#24]
11. **Rule 8 means a real 3m structure flip, not noise at the line.** Only count 3m bars that open after the fill, and need
    a close back through the break by a real margin (about 0.2R, or beyond the 3m retest high/low). Don't arm when the
    entry sits within about 0.1R of the break level. [#25; course 3.6]
12. **A 3m break alone is not enough: the 15m must agree.** Shorts need a 15m close below the last 15m higher low or a clear
    15m lower high with a bearish close at supply (mirror for longs). A 3m break inside a 15m leg of higher lows is a
    pullback: skip. If the 3m break gets no follow-through and the retest takes 10+ minutes, the break is failing. [#26]

## Other standing rules
- Risk at most 1% per call. Every call carries its reasoning (HTF bias, setup, why entry, stop and targets sit there).
- No repeated calls: one call per zone and direction, no re-entry in a zone that just stopped out, every call accounts for
  the trend. Never force a trade.
- The market *can* move; never write that it *will*. No promised returns.
- BTC and gold analysis, calls and cards use Hyperliquid price data (OKX as the executor's reference feed).
- After a session already hit its target and squeezed, a second trade in the same direction needs a closer TP1 (the first
  liquidity pool) or a skip; if price gets within about 0.2R of TP1 and stalls, take partials. [#16]

## Results by setup (filled calls, Oct 2026)
- Break retest (3m / 4h): 5 filled, 4 wins, +6.73R
- Pullback (Model A): 5 filled, 2 wins, +1.35R
- Swing failure + 3m break retest: 1 filled, 0 wins, -1R
- Failed 4h breakout + 3m break retest, armed: 1 filled (paper), 0 wins, -1R
- 4h trend + 3m break retest, armed: 2 filled, 0 wins, -0.36R (both rule 8 exits)
- 4h breakout flip-zone retest, blind limit: 1 filled, 0 wins, -1R
- Gold discretionary: 2 filled, 0 wins, -1.12R
