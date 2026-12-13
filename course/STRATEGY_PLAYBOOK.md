# Strategy playbook: the exact decision procedure for BTC and gold calls

This turns the recorded trading course (Modules 2 to 6 plus the live-example lesson) and the desk's own lessons into one
step-by-step procedure. The agent runs it top to bottom on **every** call-tracker run. The instructor and the course brand
stay anonymous: never name them anywhere.

Sources, in order of authority:
1. The lesson-by-lesson course notes (kept private: it is a paid third-party course)
2. `course/METHODOLOGY.md` (condensed rulebook; bracket numbers like [3.6] = course lesson)
3. `skills/btc-gold-setup-calls/RULES.md` (desk LESSONS.md on a running desk) rules 1-12 (what our own calls taught us; these override a generic course reading)
4. the desk's TRADE_JOURNAL.md (full reviews of every stopped call) and `course/REVIEW_METHOD.md`

In this public repo the desk files live elsewhere: rules in `skills/btc-gold-setup-calls/RULES.md`, call tooling in `calls/`, Telegram in `telegram/`.

Education and research only. The market *can* do anything; nothing here says it *will*.

---

## Step 0. Housekeeping before any analysis

1. Read `skills/btc-gold-setup-calls/RULES.md` (desk LESSONS.md on a running desk) active rules and the last 3 entries of the desk's TRADE_JOURNAL.md. Hold them in mind for this run.
2. Run `arms_tool.py sync` and import armed retests that fired on the VPS (track them, never re-post).
3. Load open calls from the desk's open_calls.json. At most **one open call per asset**. No duplicates of an open or
   just-stopped zone (lesson #15: no re-short after a post-target squeeze until an SFP plus a 3m break confirm).
4. Data: Hyperliquid candles for BTC and XAU (user rule). OKX public candles (BTC-USDT-SWAP, XAU-USDT-SWAP) are the
   fallback the current scripts use. Gold: skip while its market is closed.
5. Time filter: no gold breakout longs 00:00-06:00 Dubai (rule 2). Weekends and 00:00-07:00 Dubai: A+ setups only with a
   clean 4h hold (rule 10).

## Step 1. Swing layer (4h): bias

Map with the structure rules [3.1-3.4, 3.9]:
- **BOS** = candle **body close** beyond the prior swing wick in the trend direction. A wick only = **SFP** (liquidity grab).
- **Protected point** = the extreme between breaks (lowest low between a high and the moment it is taken) [3.3].
- **Two-candle pullback rule**: a pullback exists only after 2 consecutive opposite-colour candles, the 2nd trading beyond
  the 1st (inside bars do not count) [3.3, 3.9].
- **Pending vs confirmed** low: confirmed only when the weak high breaks.
- **MSF/CHoCH** = body close through the protected point against the trend: flip bias, relabel.
- After an SFP of a high, the pullback low is demoted to a target: bias short toward it once an LTF break confirms [3.4].
- Staircase the BOS line after wick-only breaks [3.9]. If you have to ask whether it broke, it did not [5.3].

Output: **bias** (long / short / range), 4h protected point, 4h weak point (final target), active range high/low/EQ.

Degraded-structure check (rule 10): if the latest closed 4h already closed back inside the structure it broke, no
continuation trade until a 4h close holds beyond the level again. A 4h breakout bar with a big upper wick is weak (#21).
4h flipping back and forth inside a range under ~1.5% = chop, not a failed breakout (rule 9).

## Step 2. Location: premium / discount and the range

1. Draw the active range or impulse: high, low, **EQ (50%)** [5.2]. A range is valid only once price touched EQ.
2. **Longs only in discount (below EQ). Shorts only in premium (above EQ). Never trade at EQ or at a range POC** [5.2, 5.4].
3. Break vs deviation [5.3]: a break goes beyond the edge by more than ~30-50% of range height with conviction; a poke
   that closes back inside is a deviation (extend the edge).
4. Rule 7: no longs in premium, and no quick-flip long right after an aggressive single-leg rejection from the high (shorts
   mirror). Owner-approved exception: after a failed 4h breakout (double top or SFP above the high closing back inside), a
   short at or below the midpoint after a closed 3m break of the last higher low and a holding retest, still 2R+ with the
   stop beyond the swing. Mirror for longs.

## Step 3. Point of interest (POI) and liquidity map

Mark, on 4h and 15m:
- **Order blocks** [4.5-4.7]: last opposite candle(s) before the impulse; valid only if it **left an imbalance (FVG)** and
  **caused a BOS**. Extreme vs decisional. Mitigation = retrace in, reject, break structure; once mitigated, delete it.
- **FVGs** [4.4]: 3-candle gaps. Qualify OBs; not traded alone.
- **Flip zones** S2D / D2S [4.9]; **breaker blocks** [4.10]; **inducement** lows just above a demand OB [4.11] (our stop
  goes below the OB, never below the inducement low).
- **Range-based zones** for RIMC [6.2]; **Golden Zone** for Model G [6.4, 6.5].
- **Liquidity**: equal/semi-equal highs/lows, liquidity curves, trendline swings, the obvious stop pools beyond swings [4.12].
- Zone scorecard [4.13]: structure broken (swing > internal > fractal), flip zone, liquidity swept first, volume POC in the
  zone, inducement before it. Higher score = higher conviction.

## Step 4. Internal layer (15m): is the pullback over?

- A 15m MSF in the direction of the 4h bias says the 4h higher low (or lower high) is probably in [3.5, 3.8].
- **Rule 12**: the 15m must agree before any 3m trigger. Shorts: a 15m close below the last 15m higher low, or a clear 15m
  lower high with a bearish close at supply. Mirror for longs. A 3m break inside a 15m leg of higher lows is a pullback: skip.
- How price reached the POI [6.7]: **aggressive return** (one fast leg) = no quick flip, wait for a LTF range and Model 1/2
  or SFP. **Controlled return** = a LTF flip is acceptable. **As above, so below**: supply right above a demand entry needs
  proof it failed (SFP of the reaction low, trapped shorts, or an aggressive break above supply).

## Step 5. Pick the model

Only these models are callable (backtest-kept, see `course/BACKTEST_REPORT.md`):

| model | when | entry | stop | targets |
|---|---|---|---|---|
| **Break-retest** (desk favourite, rule 1) | confirmed 4h or 15m break, first retest with a closed 3m confirmation | limit at the first retest level, not a deep pullback (rule 3); a few ticks inside the rejection wick so it fills (#17) | beyond the 15m protected swing plus buffer (~0.05%, ~40 on BTC) (rules 6, 9) | TP1 first liquidity/internal high, TP2 next liquidity beyond the fresh extreme |
| **Model A** 3-layer continuation [3.6, 3.7] | 4h BOS, 15m MSF + pullback (2-candle), 3m downtrend inside it | 3m break of the last lower high (long) | beyond the 15m protected low when measuring RR (rule 6) | TP1 15m internal high (de-risk), final 4h weak high |
| **RIMC** [6.2] | range, initiation (BOS out), mitigation (touch of the outer edge of the range box), continuation | touch of the outer edge, optional LTF MSF | beyond the far side of the zone or LTF swing; invalid on a body close through the far edge | next liquidity, then the HTF objective |
| **Model G** False First Break + Golden Zone [6.4, 6.5] | HTF demand tapped, flip bullish, sharp bearish break with FVG/liquidity left behind | limit at the near edge of the Golden Zone (origin of the leg that broke both internal and HTF structure) | below its far edge | just above the swing high before the FFB |

Rejected out of sample (do **not** call systematically): Model B SFP reversal, C flip zone on its own, D range deviation,
F Wyckoff taps, PO3. They may only add confluence. A blind limit at a flip zone with no 3m confirmation failed (#18).

## Step 6. Trigger (3m fractal layer)

- Wait for a **closed 3m body break** in the trade direction off the POI. A wick does not count.
- If the 3m is printing lower highs into a long zone (or higher lows into a short zone), skip (#18).
- If the break gets no follow-through and the retest takes 10+ minutes, the break is failing (rule 12).
- For an **armed retest** (VPS fires it): the arm level must be at least ~0.1R beyond the break level (rules 11, 12), the
  stop beyond the 15m protected swing with buffer (rule 9), 60-minute expiry, never while a call is active on that symbol,
  never re-arm the same level (`arms_tool.py list` first).

## Step 7. Risk, stop and RR

1. The trade starts from the invalidation [2.2]. Stop = beyond the **real** protected swing, not a micro-low inside the
   obvious stop pool (rule 6, #21 swept 82,490 while the 82,312 protected low held).
2. **Never tighten the stop to reach 2R** (rule 6). Measure RR from the structural stop. **RR to TP1 >= 2 or skip.**
3. Size = risk $ / stop distance. **Risk at most 1% of current equity** (2% only on the owner's explicit override). Size at
   ~0.9% so fees land it at 1%. Liquidation price must sit well beyond the stop [2.x].
4. Stops and targets are fixed at structure, never moved to improve RR [2.4].

## Step 8. Targets

- TP1 = next internal high/low or first opposing zone (first liquidity pool). If the session already hit its target and
  squeezed, TP1 must be the closest pool or skip (#16).
- TP2 = HTF weak point, equal highs/lows, or next liquidity beyond a fresh extreme. A **fixed TP2 limit** beats a trailing
  runner because spikes into liquidity reverse fast (#19).
- Counter-trend: one target only (next opposing zone or previous swing); close fully if it fails [6.6].
- MTF structure gates the target: no range-low target while mid-TF structure is still bullish [5.6].

## Step 9. Management after the fill

1. **TP1: take half and/or move to breakeven.** Mandatory de-risk at each higher layer's high point [3.6].
2. **Rule 8 early exit**: a 3m close back through the break level by a real margin (~0.2R or beyond the 3m retest
   high/low), counting only 3m bars that open after the fill (rule 11) = de-risk or exit. Don't wait for the stop.
3. **Rule 4 / #20**: when the runner first reaches ~+2.5-3R, flag breakeven or a trail to the owner on that run; if the 4h
   stalls with the runner +2R, tighten.
4. Within ~0.2R of TP1 and stalling: take partials (#16).
5. MTF break against the trade: take profit, hedge or breakeven [6.5]. Pro-trend: hold toward the new extreme until MTF flips.
6. After a target is hit, discard the old leg's internal structure and zones; remap from the extreme [3.10].

## Step 10. Pre-call checklist (all yes, or no signal)

1. 4h bias clear; protected and weak points marked; no degraded 4h close (rule 10).
2. Location right: longs in discount, shorts in premium; not at EQ or POC (rule 7).
3. A scored POI (valid OB with imbalance that broke structure, flip zone, range zone, or Golden Zone).
4. How price got there judged (aggressive vs controlled; as above, so below).
5. 15m agrees (rule 12) and a closed 3m body break confirms.
6. Stop beyond the real 15m protected swing plus buffer; RR >= 2 to TP1 from there (rules 6, 9).
7. Targets at liquidity.
8. Not a repeat of a recorded mistake or a just-stopped zone; time filters pass (rules 2, 10); one call per asset; risk <= 1%.
9. Written reasoning ready: **HTF bias, the setup, why entry / stop / targets sit there, the invalidation (skip level), main risk.**

If any answer is no: **no signal, stay quiet.** Never force a trade.

## Step 11. Publishing

- Card via `telegram/trade_signal.py --send` with SIGNAL_FOOTER="Manual call by Degen Desk · Not financial advice".
  Goes only to the two approved groups (Degen desk, Being Invested Club). Never reply to group messages.
- Same call to the owner in chat with the chart, in the owner's style: no emojis, bold key words, short, "can" not "will".
- Log it in the desk's open_calls.json; `calls/push_calls.py sync` sends it to the VPS executor (degen-calls).

## Step 12. After every closed call (self-improvement mode)

1. One post-mortem line in `skills/btc-gold-setup-calls/RULES.md` (desk LESSONS.md on a running desk) (entry, fill, MFE, MAE, exit, R, stop hunt or not, lesson).
2. Stopped or failed call: full review in the desk's TRADE_JOURNAL.md using `course/REVIEW_METHOD.md`: was it a **valid course
   setup that simply lost**, or an **analysis mistake** (structure, liquidity, entry, timing, invalid setup)? Check SFPs,
   OBs, FVGs, premium/discount. Cite the course lesson numbers and the source file.
3. A repeated mistake becomes a new numbered hard rule in LESSONS.md.
4. Never claim a video was reviewed unless its transcript or file was actually read; otherwise say only the notes were used.
5. Short review to the owner in chat (not Telegram).

## Record behind the rules (from desk/LESSONS.md)

- Break retest: 5 filled, 4 wins, +6.73R. Model A pullback: 5 filled, 2 wins, +1.35R.
- SFP + 3m retest: 1 filled, -1R. Failed 4h breakout armed: -1R. Armed 3m-only BTC: -0.36R (rule 8 exits). Blind limit at a
  flip zone: -1R. Gold discretionary: 2 filled, -1.12R (systematic strategy failed gold backtests; gold is discretionary).
