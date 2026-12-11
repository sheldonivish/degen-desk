# Degen Desk course methodology (BTC and gold setups)

This is the trading method the desk's BTC and gold calls, the Lighter/Arcus autopilot and the call reviews are built on.
It is our own condensed write-up of a recorded smart-money / market-structure trading course (Modules 2 to 6 plus a
live-example lesson). The instructor and the course brand are kept anonymous on purpose: never name them, in any output.
Section numbers in brackets (for example [3.6]) point to the course lesson a rule comes from, so reviews can cite it.

Education and research only. Not financial advice. The market *can* do anything; nothing here says it *will*.

How to use it:
- Before any new call, walk the **pre-call checklist** at the end, then the desk's own hard rules in
  `skills/btc-gold-setup-calls/RULES.md`. A setup that fails either is a skip.
- In a stopped-call review, classify the loss with `course/REVIEW_METHOD.md` and cite the rule numbers below.
- The coded version of these rules lives in `autopilot/course_engine/` (engine.py, setups.py, sim.py). Backtest results
  are in `course/BACKTEST_REPORT.md`.

---

## 1. Risk and money management [Module 2]

1. **The trade starts from the invalidation, not the entry** [2.2]. Find where the idea is wrong (the stop), then size.
2. **Risk 1% of current equity or less per trade** [2.0, 2.2]. Recalculate on every trade so losing streaks shrink in
   dollars. Calculators ignore fees and funding, so size at about 0.9% to land at 1% all-in. The desk caps calls at 1%.
3. **Size = risk in dollars / stop distance** [2.2]. Leverage does not change dollar P&L; only position size does [2.x].
4. **Never get liquidated** [2.x]. Leverage must be low enough that the liquidation price sits well beyond the stop.
5. **Stops and targets are fixed at structure. Never move them to make RR look better** [2.4].
6. **Minimum planned RR is 2 to the first target; 3+ preferred** [2.4]. A later, tighter entry (an LTF higher low) with the
   same stop logic raises RR. De-risking (partials, breakeven) lowers realised RR, so plan for higher RR.
7. **Drawdown math** [2.0]: -10% needs +11%, -50% needs +100%. Protect capital first; never take a trade to be in one.
8. **Goals per week or month, not per day** [2.5], so you never force trades. Once the goal is met, be satisfied.

## 2. Market structure [Module 3]

### 2.1 Definitions
- Uptrend = higher highs and higher lows; downtrend = lower highs and lower lows; a range is a sideways trend [3.1].
  Trade with the trend; counter-trend trades are short-lived.
- Swing points are turning points; the moves between them are expansion legs [3.2].
- **BOS (break of structure)** = a candle **body close** beyond the prior swing's wick, in the trend direction [3.2, 3.4].
- **Protected (strong) point and targeted (weak) point** [3.2]: after a low causes a BOS it becomes the protected low; the
  high it made is the weak (targeted) high. Strong points should hold, weak points should break. Downtrend is the mirror.
- **MSF (market structure flip, a CHoCH)** = a body close through the protected point, against the trend [3.2]. Drop old
  labels; the last weak high becomes the protected high and you start looking for shorts.

### 2.2 Drawing rules
1. **The protected point is the extreme between breaks** [3.3]: in an uptrend the protected low is the lowest point
   between the high and the moment that high is taken. Everything in between is internal and not drawn.
2. **Two-candle pullback rule** [3.3]: a pullback only counts once 2 consecutive opposite-colour candles print on the
   structure timeframe. Alternating colours are a neutral range. Until then the swing high keeps trailing.
3. **Inside bars do not count** [3.9]: the 2nd pullback candle must trade beyond the 1st. A bullish-coloured 2nd candle that
   still makes the new low is valid but 50/50; prefer LTF confirmation.
4. **Pending vs confirmed** [3.3]: after the pullback, the low is pending; it is confirmed only when the weak high breaks.
5. **SFP (swing failure pattern)** [3.4]: a wick beyond the prior swing that closes back inside is a liquidity grab, not a
   BOS. After an SFP of a high the pullback low "failed its job": it is demoted to a targeted low, bias flips to shorts
   toward it. An SFP is confirmed only by an LTF structure break the other way [3.9].
6. **Staircase the BOS line** [3.9]: after a wick-only break, the BOS line moves to the new wick high; a real BOS now needs
   a body close above that wick. Repeated wicks can mean accumulation or distribution.
7. **Clear breaks only** [3.9]: if a close sits right on the line, wait for follow-through. If you need to question a
   break, it is not one [5.3]. A barely-through HTF close can be read as an SFP on the neighbouring timeframe [3.10].
8. **Higher timeframe takes precedence** [3.9]: if 10m shows a body-close BOS but 15m only a wick, treat it as an SFP.

### 2.3 Layers and timeframe buckets [3.5, 3.8]
- Three layers: **swing (HTF, e.g. 4h)**, **internal (MTF, e.g. 15m)**, **fractal (LTF, e.g. 3m)**. Trade in the direction
  of the swing layer.
- **The lower layer leads the higher one**: after a 4h BOS, a 15m bearish MSF says the 4h high is likely in (pullback
  started); a 15m bullish MSF back says the 4h higher low is likely in. 3m leads 15m the same way.
- Each layer down is less reliable (more fakeouts). Do not go to seconds charts.
- **Buckets**: fractal 1/2/3/5m, internal 10/15/30m, swing 1h-4h up to 18h/D. Never mix far-apart timeframes. A leg that
  fails the 2-candle rule on one timeframe may be validated on another in the same bucket, which can give an earlier BOS
  line and better RR with the same protected point.

### 2.4 Starting, stopping and weakening [3.10, 3.11]
- Once price touches the swing target (BOS or SFP), the internal structure that led there is irrelevant: reset and remap
  internal structure from that extreme. Internal can flip against the swing while the swing protected point holds.
- At a very-HTF point of interest that swept liquidity you may start a fresh bullish read from that low.
- **Weakening trend**: shrinking % extensions from swing high to swing high often roll into a range before a flip.

## 3. Using structure for entries, stops and targets [3.6, 3.7] (Model A)

The core continuation model, all three layers aligned:
1. **4h**: bullish BOS. Mark the 4h protected low and the 4h weak high (final target). Wait for the pullback.
2. **15m**: map the pullback. A 15m bullish MSF means the 4h higher low is probably in.
3. **15m pullback again** (2-candle rule), then **3m**: map the 3m downtrend and enter on the 3m break of the last lower high.
4. **Stop**: beyond the 3m protected low wick (desk rule: beyond the 15m protected low when measuring RR; see RULES.md 6).
5. **TP1 = the 15m internal high**: take partials or move to breakeven there. **Mandatory de-risk**: for every layer you go
   down, de-risk at the higher layer's high point, because it may SFP.
6. **Final target = the 4h weak high.**
7. **Early exit**: if the entry timeframe (3m) structure flips back against you before the target, de-risk or exit.
8. **Re-entry loop**: after the 15m high is taken, the 15m higher low is the new protected low; wait for the next 15m
   pullback and 3m break, enter again, until the 4h objective is hit or the 15m protected low breaks.
- The "lazy" entry on the 15m break is only valid if RR allows it (it usually doesn't).
- A 3m MSF against a still-bearish 15m is aggressive: target only the 15m internal high.
- Skip if RR to TP1 is under about 2.

## 4. Smart money: liquidity, imbalances, order blocks [Module 4]

### 4.1 Why price moves [4.1, 4.2]
- Price moves to **attack liquidity, generate liquidity, or rebalance an imbalance**. Large players leave footprints.
- Limit orders halt price, market orders push it. Big players fill limit orders against retail market orders (entries,
  stops, liquidations), obtained by **inducement** (luring retail in, shows as chop) or by **force** (sweeping stops).
- **Stops sitting just beyond obvious swings are liquidity.** That is the basis for SFPs and sweeps.

### 4.2 Volume [4.3]
- A range is liquidity being built and shows as a **low-volume valley**. Do not trade low-volume chop ranges.
- Volume is extra confirmation that large players are present; read it as time volume or a fixed-range volume profile.

### 4.3 Fair value gaps (imbalances) [4.4]
- 3-candle pattern. Bullish FVG: the gap between candle 1's high and candle 3's low. Bearish: candle 1's low to candle 3's high.
- FVGs are not traded on their own; they mark inefficiencies that qualify order blocks. Not every gap fills.
- **Liquidity curve**: a run of rising higher lows where stops trail up is resting liquidity and a later target.

### 4.4 Order blocks (supply and demand) [4.5-4.7]
- **Demand OB** = the last down candle(s) before the up move (sell to buy). **Supply OB** = the inverse.
- Drawn from the OB candle's high to its low; if the push candle's wick goes below, extend the zone to that wick.
  Consecutive candles may be grouped into one zone.
- **Validity rule: it must leave an imbalance.** Only one push candle may overlap the zone before price is out (candle 3's
  low above the OB high). If it needs two or more candles, it is invalid on that timeframe; flip through **standard
  timeframes** until the move is one candle plus an FVG.
- **It must have caused a break of structure** to be a valid point of interest.
- Every valid OB inside a leg counts (pivot zones), not only the last one. **Extreme** = the OB at the origin of the leg;
  **decisional** = valid OBs above it. The **demand range** = the whole pullback before the BOS; price can turn anywhere
  inside it and leave every OB untouched. Thinking price must tag an OB is the biggest mistake.
- **Mitigation needs all three, in order**: price retraces into the OB, rejects, then breaks some structure. Touching,
  ranging inside or wicking is not mitigation. **Once mitigated, delete the zone.**
- **Nested OBs**: a smaller-timeframe OB inside a bigger one stays valid if the bigger one mitigates without reaching it.
  Price often SFPs the obvious swing first, then taps the untouched nested OB.

### 4.5 Chains, flip zones, breakers, inducement [4.8-4.11]
- **Demand chain**: in an uptrend every higher low bounces off a fresh demand OB formed after each BOS. While the chain holds,
  assume continuation. **Control changes only when a zone in the chain fails.** Triangles = a supply chain vs a demand
  chain; the side whose chain fails loses.
- **Fakeout rule**: an unmitigated HTF supply sitting above a breakout, not connected to the supply chain, makes the breakout
  likely fake. Do not long into it; it is an area of interest for a short.
- **Flip zones (Model C)**: **D2S (short)**: at an HTF bearish POI, price taps internal demand, reacts, fails to make a new
  high, then breaks the demand; the supply OB that broke it is the flip zone, short its return. **S2D (long)** is the
  mirror; a close or even a wick above the supply is enough sign that supply is failing. **A reaction at the first zone is
  mandatory.** Target the very next opposing zone only.
- **Breaker block**: a valid OB blown through by one candle with imbalance and no reaction flips role. Pivot OBs only, lower
  quality, target only the next high.
- **Inducement**: a swing low formed just above a demand OB without tapping it. Price later sweeps it, taps the OB and
  reverses. OBs with inducement are very strong. Do not treat that first shallow low as protected; **our stops go below
  the OB, not below the inducement low.**

### 4.6 Liquidity targets and return to zone [4.12]
- Liquidity curves / trendlines (swings that never took the previous one) are targets, not support.
- **Equal or semi-equal highs/lows** = double liquidity; triple = triple the reason to go there.
- Structure fails because large players temporarily flip it to build or attack liquidity or to mitigate an untouched zone.
- **Targets come from liquidity**: default TP is the previous structural high; you may extend to strong liquidity just beyond.
- **Two entry styles**: (1) **limit** at the POI when the move into it built a clean liquidity curve; (2) **reaction entry**
  when the drop into the POI was fast with no curve: wait for LTF confirmation, never a blind limit.

### 4.7 Zone scorecard [4.13]
Score a zone on: (1) **structure** broken by its move (swing > internal > fractal, and by how much); (2) **flip zone**
(demand that made supply fail); (3) **liquidity swept** before the break; (4) **volume**: POC of the expansion leg that
created the OB sitting in or at the OB; (5) **inducement** just before it. Bonus: an OB formed **without** sweeping prior
liquidity ("ugly") tends to become liquidity itself and get wicked.

## 5. Ranges [Module 5]

1. **Ranges generate liquidity** above and below [5.1]. Price usually ranges at HTF points of interest; assume the POI holds
   (the majority case): price pokes beyond the range to take stops and induce the wrong side, then reverses.
2. **Range tool** [5.2]: range high, range low, **EQ (50%)**. Front-run it from structure (new swing high to prior swing low).
   **A range is valid only once price touches EQ.** Wicks beyond an edge move that edge to the new wick tip.
3. **Premium = above EQ: shorts only. Discount = below EQ: longs only. Never long the range high or short the range low.
   Do not trade at EQ** [5.2, 5.6].
4. **Break vs deviation** [5.3]: a break goes beyond the edge with conviction, more than about 30-50% of the range height,
   and retires the range. A deviation pokes out and closes back inside; extend the edge to the new extreme. Judge on the
   highest sensible timeframe. **Deviation trade (Model D)**: wait for an LTF MSF back inside, target the opposite edge.
5. **Volume in a range** [5.4]: fixed-range profile from the first range low to the breaking candle, value area 70%,
   ~200 rows. Sell above VAH, buy below VAL, **never trade at the POC** inside an active range. After a breakdown the old
   range becomes supply; the pullback should form its lower high between VAL and POC and not reclaim the POC.
6. **Wyckoff taps (Model F)** [5.5]: Tap 1 is bait: never trade it, never put a stop behind it. Tap 2 wicks beyond Tap 1 and
   closes inside. **Model 1** (3-tap): T3 sweeps T2, then reversal. **Model 2**: T3 is a higher low (accumulation) or lower
   high (distribution). Model 2 T3 must sit in the correct half, sweep internal liquidity, and mitigate an OB/imbalance.
   Count taps on both sides. Enter on the return to the zone after the shift out, never on the sweep itself.
7. **Trading ranges** [5.6]: the easy trades are sweeps of the edges. **Mid-timeframe structure gates the target**: you
   cannot target the range low while mid-TF structure is still bullish. Aggressiveness ladder: front-run the likely flip
   zone (aggressive), short the formed flip zone's retest (safer), wait for the mid-TF break (safest). A higher-timeframe
   SFP outweighs a local one. Stop above the local lower high or the extreme. **De-risk at EQ and at POC/VAH/VAL;** the final
   target is the opposite edge.
8. **Range SFPs** [5.7]: do not short an HTF SFP blindly on the candle close. Find the local range on a lower timeframe and
   short the candle close that breaks the most recent higher low after the sweep, stop above the absolute high.
9. **Poor breaks / Power of Three (PO3)** [5.8]: after a break without follow-through, look for a PO3 (range, manipulation,
   expansion). Key condition: **liquidity left behind** in the original range. Do not breakout-trade the move; enter on a
   Model 2 accumulation inside the manipulative range, stop below its SFP low, target beyond the original range's high.
10. **Ambiguous and nested ranges** [5.9, 5.10]: after a liquidation wick, do not expect a textbook range soon. Box a local
    range inside the macro one and trade its edges. Any range that meets the rules can be traded. **Demand is where ranges
    form.** A local range in the premium of a bigger range favours shorts; in discount, longs.

## 6. Execution and order flow [Module 6]

1. **Expectational order flow** [6.1]: plan the path from entry to target from structure, OBs and liquidity.
2. **RIMC continuation** [6.2] = Range, Initiation (the BOS out of the range), Mitigation (pullback into the range box),
   Continuation. The whole range high-to-low is the range-based zone; **mitigation only needs a touch of its outer edge.**
   Optional LTF MSF inside it as confirmation. Stop beyond the far side of the zone or the LTF swing. Invalidated by a body
   close through the far edge.
3. **Breaks in the chain** [6.3]: a range-based supply price never returned to stays a magnet. Local structure can fake you
   to go and mitigate it, even against the HTF objective.
4. **False First Break (FFB) and Golden Zone (Model G)** [6.4, 6.5]: after price taps HTF demand and flips bullish, switch to
   bull mode. A sharp bearish break right after is often an FFB that traps structure traders, allowed only if there is an
   FVG or liquidity left behind to draw price back. **Golden Zone** = drop a timeframe inside the range-based demand and box
   the origin of the leg whose break triggered both the internal and HTF breaks. Long a limit at its near edge, stop below
   its far edge, TP just above the swing high before the FFB.
5. **Navigating** [6.5]: an MTF break against the HTF trend says the HTF swing point is in and a pullback began. **Never
   blindly trade a zone**: require LTF confirmation (a flip, or a Model 1: semi-equal lows, SFP of them, bullish BOS). Do
   not target the HTF swing point until MTF structure is back in line. After the HTF target is hit, discard the old leg's
   internal structure and zones. If price flips before your target, ask what you missed. If an OB has conflicting signals,
   wait. **If MTF structure breaks against you in a trade, take profit, hedge or move to breakeven.**
6. **Planning** [6.6]: switch bias as soon as a structural high/low breaks. **Counter-trend: target only the next opposing
   zone or previous swing, and close completely if it fails.** Pro-trend: hold toward the new extreme until MTF flips against
   you. Move to breakeven once the trade moves your way; take partials at every intermediate opposing zone and major swing.
   Even with a valid RIMC, avoid aggressive longs in premium. Entry = LTF confirmation inside an MTF/HTF POI or a RIMC
   mitigation; stop just beyond the extreme wick of the LTF confirmation structure.
7. **Time and confirmations** [6.7]: judge **how** price reached the POI.
   - **Aggressive return** (one fast leg into the POI): no quick flip; you will likely reject off the supply that leg left.
     Wait for an LTF range and a Model 1/2 or SFP first.
   - **Controlled return**: an LTF flip at the POI is acceptable.
   - **"As above, so below"**: with supply directly above a demand entry, do not long a mere flip; wait for proof supply
     failed: an SFP of the reaction low, trapped shorts (Model 2), or an aggressive break above supply (flip zone).
   - The first break often fails into the deeper extreme demand: split into two limits (new flip zone and extreme demand).
8. **Live application** [L1]: plan a tree of if/then scenarios per zone before the session (which zone to long, when a scalp
   short is allowed, what a blast-through vs a slow grind into supply means). Take the first TP early and leave a runner
   to the HTF target.

## 7. Setup catalogue (what the desk calls and codes)

| id | name | course source | status in our backtest |
|---|---|---|---|
| A | 3-layer continuation (4h bias, 15m flip and pullback, 3m break) | 3.6, 3.7 | kept (BTC) |
| G | False First Break into the Golden Zone | 6.4, 6.5 | kept (BTC) |
| RIMC | range, initiation, mitigation, continuation | 6.2 | kept (BTC) |
| B | SFP plus LTF MSF reversal (and range-high SFP) | 3.9, 5.7 | rejected out of sample |
| C | S2D / D2S flip zone | 4.9 | rejected |
| D | range deviation back inside | 5.3, 5.4 | rejected |
| F | Wyckoff tap model, 3rd tap | 5.5 | rejected |
| PO3 | poor break, liquidity left behind | 5.8 | rejected |
| E | range-break pullback into VAH/POC | 5.4 | tested |

The live desk's best record is the **break-retest** family (a confirmed 4h/15m break, then the first retest with a 3m
confirmation), which is Model A / RIMC executed at the retest. See RULES.md for what our own calls taught us.

## 8. Trade management summary
- Stop at structure (protected point plus a buffer beyond the obvious pool), never moved to improve RR.
- TP1 at the next internal high/low or first opposing zone: partial (half) and/or breakeven.
- Runner to the HTF weak point or next major liquidity; a fixed TP2 limit at the next liquidity beyond a fresh high often
  beats a trailing runner because spikes into it reverse fast.
- De-risk or exit on an entry-timeframe flip against the trade, or an MTF break against it.
- Counter-trend trades: one target only, close fully if the opposing zone fails.

## 9. Pre-call checklist (all must pass, or skip)
1. HTF (4h) bias is clear: last BOS/MSF, protected and weak points marked.
2. Location: longs only in discount, shorts only in premium, of the active range or impulse. Not at EQ or a range POC.
3. A point of interest: valid OB with imbalance that broke structure, flip zone, range-based zone, or Golden Zone. Score it.
4. How price got there: aggressive or controlled return; what sits directly above/below ("as above, so below").
5. Confirmation: an LTF structure break in the trade direction (body close), aligned with the MTF where possible.
6. Stop beyond the real protected swing (not a micro-low in the obvious stop pool), RR at least 2 to TP1 measured from there.
7. Targets at liquidity: internal high/low for TP1, HTF weak point or equal highs/lows for TP2.
8. Not a repeat of a zone that just stopped out; no forced trade; risk at most 1%.
9. Written reasoning: HTF bias, the setup, why entry, stop and targets sit where they do, the skip condition, the main risk.
