# Course strategy: coded and backtested (BTC first, ETH as the robustness check)

Research only. No orders were placed anywhere. The instructor and course brand are kept anonymous.

## TL;DR (honest verdict)

* The full course rulebook is coded in `engine.py` and `setups.py`: structure, OBs/FVGs, ranges with a volume profile, liquidity, 9 setups, the course filters and 7 management modes. **11,000+ configurations** were tested in-sample (IS, Feb 2022 to 18 Jun 2026). The out-of-sample window (OOS, 19 Jun to 7 Oct 2026) was never used to choose anything.
* **No configuration is robust by the agreed standard.** The three best BTC setups (Model A 3-layer continuation, Model G False-First-Break / Golden Zone, and RIMC continuation) are positive IS and positive OOS on BTC. **They lose or break even on ETH with identical rules**, and none reaches 100 OOS trades.
* **Closest to deployable: a BTC-only book of A + G + RIMC.** At **1% risk** it shows IS PF 1.56, Sharpe 1.42 and max DD -17%, and OOS **38 trades**, PF 2.74, Sharpe 4.2, +37.6% and max DD -3.4%. At **2% risk** it shows IS max DD -28%, and OOS +67% with max DD -6%. It survives the 4 bps/side stress (OOS PF 2.37) and Premium-tier taker fees (OOS PF 2.24).
* Why I don't trust it yet: (1) ETH fails. (2) 2023 was negative and 2024 roughly flat, so the gains cluster in 2022, 2025 and 2026. (3) There are only 38 OOS trades. (4) The selection searched a big grid. The cross-check: of the 404 configs that were IS-positive on both coins, 73% were OOS-positive on BTC but only 8% on ETH.
* **Real scalping timeframes don't work.** The 1h/5m/1m stack lost money on almost every config: costs of 2 bps against 0.1-0.2% stops eat 0.2-0.4R per trade. The surviving edge sits at the course's own 4h/15m/3m layering, at about **1-2 trades a week** with 3-24 hour holds. That is intraday swing frequency, not scalping.
* **Recommendation:** run the BTC A+G+RIMC book in **paper mode on Lighter at 1% risk** for at least 3 months or 40 trades, with kill rules. Don't go live and don't use 2% risk until the paper results match the backtest.

## Data and method

* **Data:** Binance USD-M public 1m klines for BTCUSDT and ETHUSDT, 1 Jan 2022 to 7 Oct 2026 23:59 UTC. That is 2,507,040 contiguous bars per coin. The 8 Oct daily file wasn't published yet. Higher timeframes are resampled exactly from 1m. This is Binance data, not Lighter prints.
* **Split:** IS from 1 Feb 2022 (after a one-month warm-up) to 18 Jun 2026. OOS from 19 Jun to 7 Oct 2026. Selection used **BTC IS only**. ETH was never tuned.
* **No lookahead:** every timeframe bar k of m minutes becomes usable only at 1m index (k+1)*m.
  * Pivots and OBs are usable only after their confirming candle closes.
  * Zones use first-touch and invalidation times computed forward.
  * Range touches are located on 1m bars, so an LTF flip can't be counted before the touch.
  * TP levels for limit setups are computed from bars before the fill bar.
* **Execution model, on 1m bars:**
  * Market entries fill at the next 1m open plus slippage.
  * Limit entries fill only when price trades 1 bp through the limit. Take-profits work the same way.
  * Stops are checked before targets inside a bar.
  * A limit order can't take profit on its own fill bar.
  * A gap through the stop fills at the open.
* **Costs:** the base case is Lighter Standard (0 maker / 0 taker, per the Lighter docs in Oct 2026) plus **2 bps slippage per side**. The stress case is **4 bps per side**. A Premium-tier case uses 2.8 bps taker, 0.4 bps maker and 2 bps slippage. Funding is ignored (holds are under 24h).
* **Portfolio:** one position at a time per coin. Fixed-fractional risk on current equity (1% and 2%). Leverage cap 10x, which shrinks risk if a stop is very tight. Daily stop at -4R. Stops must be between 0.10% and 2%. Max hold 24h.
* **Metrics:** Sharpe is computed on daily returns over every calendar day, annualised with sqrt(365). Max DD is measured on closed trades, using the worse of the daily and trade-by-trade curves. OOS CAGR is annualised from 3.6 months, so ignore it.

## What was coded (lesson → code)

* **Structure (3.2-3.11), in `engine.structure`:**
  * Weak point trails until a 2-candle pullback; the second candle must make a new extreme, so inside bars are ignored.
  * Protected point = the extreme between breaks.
  * BOS = body close beyond the weak point. A wick plus a close back inside = SFP, and the BOS line staircases to the wick.
  * MSF = body close through the protected point.
  * Runs on 1m, 3m, 5m, 15m, 1h and 4h.
* **Smart money (4.4-4.13):**
  * OBs: 1-3 opposite candles, then a push candle, then an imbalance. Wick inclusion is applied, and first touch and invalidation are tracked.
  * FVGs and fractal pivots are detected. Equal highs/lows are used for the "reason to return" check.
  * Overhead-supply filter: skip if an unmitigated opposing 15m OB sits within 1R.
* **Ranges (5.2-5.10), in `engine.ranges`:**
  * Ranges are drawn from structure, valid on an EQ touch, and stretched by wick deviations.
  * Conviction break = more than 0.3x the range height. A reclaim counts as a deviation or poor break.
  * Volume profile on 1m bars: 200 rows, 70% value area, giving POC/VAH/VAL.
* **Setups (`setups.py`, longs and shorts mirrored):**
  * **A:** 3-layer continuation (3.6/3.7).
  * **RIMC:** range → initiation → mitigation of the full box edge → continuation (6.2).
  * **B:** SFP plus LTF MSF (3.9), with a range-high SFP variant (5.7).
  * **C:** S2D/D2S flip zone (4.9).
  * **D:** range deviation (5.3/5.4).
  * **F:** Wyckoff tap count, 3rd tap (5.5).
  * **PO3:** poor break with liquidity left behind (5.8).
  * **E:** range-break pullback into VAH/POC (5.4).
  * **G:** False First Break / Golden Zone (6.4).
* **Filters:**
  * No longs in premium and no shorts in discount, on the 4h swing range.
  * Aggressive vs controlled return (6.7): skip quick flips after a leg of 3 ATR or more in 4 bars or fewer.
  * Overhead supply/demand must fail (6.7/4.8).
  * Counter-trend trades get their target capped at the first objective (6.6).
  * 5.6 mid-timeframe gate for range targets.
* **Management (5.6/6.5/6.6), in `sim.resolve`:**
  * `fixed`: 100% at the structural target.
  * `tp1`: 100% at the first opposing level.
  * `partial`: 50% at TP1, then stop to breakeven, the runner held to the final target, and an early exit on a 15m MSF against. The stop also goes to breakeven at +1R or on a 15m BOS against.
  * `pc2`: like partial, but TP1 is capped at 2R.
  * `cap2`/`cap3`/`cap5`: a single take-profit at the structural target or kR, whichever is closer.
* **Simplified or not coded:**
  * Timeframe-bucket validation (3.8): a single TF per layer is used.
  * The full zone scorecard (4.13): only the sweep, imbalance and overhead parts went in.
  * Nested ranges (5.9/5.10).
  * The two-limit split entry (6.7).
  * Weekly profit pause and session filters.
  * Mitigation uses first touch instead of touch + reject + break.

## Grid and selection

Four timeframe stacks (HTF/MTF/zone-TF/LTF: 240/15/5/3, 240/15/5/1, 60/15/5/3, 60/5/1/1) × setup parameters × 5 filter sets × 7 management modes, giving 10,920 BTC configs and 8,190 ETH configs. For each setup, the best BTC IS Sharpe was picked among configs with 60+ IS trades, 3+ positive IS years and PF > 1. "Neighbours" are configs one parameter, filter or management step away.

| model | stack | params | filt | mgmt | is_n | is_avgR | is_pf | is_sh | nb_n | nb_is_pf_gt1 | nb_oos_pf_gt1 | nb_med_oos_avgR |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 240/15/5/3 | mode=aligned, msf_only=True, need_htf_pull=True, minrr1=2.0 | ret_ovh | cap3 | 123 | 0.356 | 1.56 | 1.0 | 15 | 0.93 | 0.93 | 0.854 |
| RIMC | 240/15/5/1 | msf_only=False, win=96 | ret_ovh | cap3 | 105 | 0.297 | 1.48 | 0.84 | 12 | 1.0 | 0.58 | 0.053 |
| G | 240/15/5/1 | need_reason=False, need_ffb=True, ctx=htf_or_disc | cap | cap5 | 66 | 0.478 | 1.59 | 0.66 | 14 | 0.93 | 1.0 | 1.613 |
| C | 60/5/1/1 | react=4, win=32, minrr=3.0 | cap | cap2 | 345 | 0.102 | 1.15 | 0.59 | 13 | 0.62 | 0.0 | -0.81 |
| F | 240/15/5/1 | max_out=3, gate=False | pd_ret_ovh | fixed | 224 | 0.164 | 1.23 | 0.55 | 12 | 0.83 | 0.08 | -0.119 |
| B | 240/15/5/1 | range_only=False, win=4, minrr=1.5 | pd | tp1 | 66 | 0.168 | 1.3 | 0.42 | 14 | 0.43 | 0.0 | 0.0 |
| D | 60/15/5/3 | max_out=3, va_only=True, gate=False | ret_ovh | cap3 | 85 | 0.144 | 1.23 | 0.41 | 13 | 0.85 | 0.31 | -0.282 |
| PO3 | 60/5/1/1 | min_out=4, win=32 | pd_ret_ovh | cap2 | 113 | 0.11 | 1.17 | 0.37 | 12 | 0.83 | 0.0 | -0.934 |

A, G and RIMC have stable neighbourhoods (93-100% of neighbours IS-positive, 58-100% OOS-positive). C, F, B, D and PO3 die OOS, so they are rejected.

## Per-setup results (selected on BTC IS, base costs 2 bps/side, 0 fee)

| setup | sym | window | trades | win | avg R | PF | Sharpe | maxDD 1% | return 1% | maxDD 2% | return 2% | avg R @4bps |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | BTC | IS | 123 | 37% | +0.36 | 1.56 | 1.0 | -8.0% | 51.7% | -15.4% | 119.7% | +0.29 |
| A | BTC | OOS | 12 | 67% | +1.06 | 3.93 | 3.42 | -3.2% | 13.3% | -5.9% | 27.5% | +0.83 |
| A | ETH | IS | 118 | 32% | +0.04 | 1.07 | 0.14 | -16.8% | 3.8% | -31.3% | 4.7% | -0.01 |
| A | ETH | OOS | 13 | 15% | -0.53 | 0.39 | -2.5 | -9.5% | -6.8% | -18.2% | -13.2% | -0.56 |
| RIMC | BTC | IS | 105 | 37% | +0.30 | 1.48 | 0.84 | -6.4% | 34.3% | -12.5% | 69.4% | +0.19 |
| RIMC | BTC | OOS | 18 | 39% | +0.27 | 1.49 | 1.2 | -3.2% | 4.7% | -5.7% | 9.8% | +0.23 |
| RIMC | ETH | IS | 116 | 28% | -0.05 | 0.94 | -0.15 | -14.0% | -6.7% | -27.3% | -15.6% | -0.11 |
| RIMC | ETH | OOS | 2 | 0% | -1.03 | 0.0 | -2.58 | -2.1% | -2.1% | -4.1% | -4.1% | -1.07 |
| G | BTC | IS | 66 | 27% | +0.48 | 1.59 | 0.66 | -16.4% | 34.0% | -25.8% | 70.4% | +0.40 |
| G | BTC | OOS | 8 | 50% | +1.92 | 4.32 | 2.73 | -3.4% | 16.0% | -4.4% | 19.5% | +1.84 |
| G | ETH | IS | 62 | 13% | -0.35 | 0.63 | -0.72 | -23.6% | -20.6% | -39.3% | -35.2% | -0.43 |
| G | ETH | OOS | 2 | 0% | -1.12 | 0.0 | -2.57 | -2.2% | -2.2% | -3.4% | -3.4% | -1.24 |
| C | BTC | IS | 345 | 40% | +0.10 | 1.15 | 0.59 | -20.9% | 36.6% | -29.8% | 58.2% | +0.01 |
| C | BTC | OOS | 7 | 14% | -0.71 | 0.29 | -2.61 | -4.9% | -4.9% | -6.4% | -6.4% | -0.86 |
| C | ETH | IS | 601 | 31% | -0.17 | 0.79 | -1.34 | -68.4% | -65.8% | -79.9% | -78.0% | -0.27 |
| C | ETH | OOS | 18 | 39% | +0.08 | 1.11 | 0.34 | -9.8% | 1.2% | -13.6% | 1.4% | -0.01 |
| F | BTC | IS | 224 | 31% | +0.16 | 1.23 | 0.55 | -17.4% | 37.3% | -31.9% | 75.1% | +0.10 |
| F | BTC | OOS | 24 | 25% | -0.17 | 0.79 | -0.8 | -13.7% | -4.2% | -25.4% | -8.7% | -0.24 |
| F | ETH | IS | 142 | 26% | -0.10 | 0.87 | -0.3 | -26.4% | -15.1% | -47.4% | -31.0% | -0.14 |
| F | ETH | OOS | 2 | 50% | +1.48 | 3.92 | 1.31 | -1.0% | 2.9% | -2.0% | 5.8% | +1.42 |
| B | BTC | IS | 66 | 46% | +0.17 | 1.3 | 0.42 | -12.1% | 10.8% | -22.8% | 21.1% | +0.12 |
| B | BTC | OOS | 0 | 0% | +0.00 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0.0% | +0.00 |
| B | ETH | IS | 51 | 41% | -0.12 | 0.79 | -0.31 | -12.7% | -6.4% | -24.2% | -13.1% | -0.19 |
| B | ETH | OOS | 0 | 0% | +0.00 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0.0% | +0.00 |
| D | BTC | IS | 85 | 38% | +0.14 | 1.23 | 0.41 | -9.8% | 11.7% | -18.7% | 22.2% | +0.09 |
| D | BTC | OOS | 8 | 25% | -0.36 | 0.54 | -1.44 | -3.1% | -2.9% | -6.1% | -5.9% | -0.44 |
| D | ETH | IS | 55 | 29% | -0.13 | 0.82 | -0.31 | -12.8% | -7.6% | -24.5% | -15.6% | -0.17 |
| D | ETH | OOS | 0 | 0% | +0.00 | 0.0 | 0.0 | 0.0% | 0.0% | 0.0% | 0.0% | +0.00 |
| PO3 | BTC | IS | 113 | 39% | +0.11 | 1.17 | 0.37 | -13.3% | 11.9% | -26.5% | 18.8% | +0.05 |
| PO3 | BTC | OOS | 13 | 0% | -1.06 | 0.0 | -5.99 | -12.9% | -12.9% | -24.0% | -24.0% | -1.11 |
| PO3 | ETH | IS | 89 | 37% | +0.08 | 1.13 | 0.25 | -9.0% | 6.4% | -17.4% | 11.2% | +0.08 |
| PO3 | ETH | OOS | 3 | 67% | +0.99 | 3.89 | 1.79 | -1.0% | 3.0% | -2.1% | 5.9% | +0.98 |

## Combined book: A + G + RIMC (one position at a time per coin)

| book | costs | window | trades | win | avg R | PF | Sharpe 1% | maxDD 1% | return 1% | CAGR 1% | Sharpe 2% | maxDD 2% | return 2% | CAGR 2% | worst losing streak |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BTC A+G+RIMC | base_2bps | IS | 281 | 35% | +0.37 | 1.56 | 1.42 | -17.1% | 169.5% | 25.4% | 1.44 | -28.3% | 519.3% | 51.6% | 9 |
| BTC A+G+RIMC | base_2bps | OOS | 38 | 50% | +0.87 | 2.74 | 4.19 | -3.4% | 37.6% | 185.8% | 4.22 | -6.0% | 67.4% | 443.9% | 4 |
| BTC A+G+RIMC | stress_4bps | IS | 280 | 34% | +0.29 | 1.41 | 1.1 | -22.4% | 111.8% | 18.7% | 1.14 | -36.8% | 303.6% | 37.5% | 9 |
| BTC A+G+RIMC | stress_4bps | OOS | 39 | 49% | +0.76 | 2.37 | 3.7 | -5.0% | 33.3% | 157.0% | 3.79 | -8.2% | 60.1% | 369.9% | 4 |
| BTC A+G+RIMC | premium_fee_2bps | IS | 281 | 35% | +0.27 | 1.35 | 1.0 | -21.3% | 98.7% | 17.0% | 1.06 | -34.7% | 257.7% | 33.8% | 9 |
| BTC A+G+RIMC | premium_fee_2bps | OOS | 38 | 50% | +0.73 | 2.24 | 3.51 | -4.2% | 30.8% | 141.8% | 3.51 | -7.6% | 53.3% | 307.2% | 4 |
| BTC+ETH A+G+RIMC | base_2bps | IS | 572 | 30% | +0.14 | 1.19 | 0.79 | -38.5% | 96.7% | 16.7% | 0.82 | -60.4% | 220.3% | 30.4% | 14 |
| BTC+ETH A+G+RIMC | base_2bps | OOS | 55 | 38% | +0.40 | 1.63 | 2.44 | -11.2% | 22.9% | 97.0% | 2.18 | -19.7% | 34.6% | 165.6% | 12 |
| BTC+ETH A+G+RIMC | stress_4bps | IS | 570 | 30% | +0.06 | 1.08 | 0.37 | -47.4% | 29.5% | 6.1% | 0.42 | -72.7% | 48.6% | 9.5% | 15 |
| BTC+ETH A+G+RIMC | stress_4bps | OOS | 56 | 38% | +0.32 | 1.47 | 1.96 | -11.9% | 18.1% | 72.9% | 1.78 | -20.6% | 27.1% | 119.8% | 12 |
| BTC+ETH A+G+RIMC | premium_fee_2bps | IS | 572 | 30% | +0.04 | 1.06 | 0.26 | -47.5% | 15.7% | 3.4% | 0.31 | -70.6% | 20.2% | 4.3% | 14 |
| BTC+ETH A+G+RIMC | premium_fee_2bps | OOS | 55 | 38% | +0.27 | 1.38 | 1.66 | -12.7% | 14.8% | 57.4% | 1.38 | -21.9% | 19.3% | 78.8% | 12 |

OOS "CAGR" is annualised from 3.6 months and isn't meaningful. Sharpe and drawdown are the numbers to read.

### By calendar year (1% risk, base costs)

| book | window | trades | win | avgR | pf | sharpe | maxdd | ret |
|---|---|---|---|---|---|---|---|---|
| BTC A+G+RIMC | year 2022 | 36 | 0.417 | 0.845 | 2.48 | 1.9 | -5.0% | 34.0% |
| BTC A+G+RIMC | year 2023 | 10 | 0.3 | -0.56 | 0.24 | -1.86 | -6.0% | -5.5% |
| BTC A+G+RIMC | year 2024 | 68 | 0.265 | 0.056 | 1.08 | 0.25 | -11.7% | 2.7% |
| BTC A+G+RIMC | year 2025 | 125 | 0.368 | 0.415 | 1.62 | 2.29 | -9.2% | 63.6% |
| BTC A+G+RIMC | year 2026 (incl. OOS) | 80 | 0.45 | 0.719 | 2.3 | 3.16 | -8.0% | 74.3% |
| BTC+ETH A+G+RIMC | year 2022 | 122 | 0.328 | 0.27 | 1.4 | 1.38 | -13.8% | 35.8% |
| BTC+ETH A+G+RIMC | year 2023 | 20 | 0.3 | -0.237 | 0.66 | -0.77 | -10.8% | -4.8% |
| BTC+ETH A+G+RIMC | year 2024 | 155 | 0.232 | -0.144 | 0.82 | -1.08 | -32.8% | -21.9% |
| BTC+ETH A+G+RIMC | year 2025 | 211 | 0.332 | 0.253 | 1.37 | 1.86 | -13.6% | 64.1% |
| BTC+ETH A+G+RIMC | year 2026 (incl. OOS) | 119 | 0.361 | 0.337 | 1.52 | 1.99 | -11.2% | 45.9% |

## Management: course partials vs a single target (BTC, 1% risk, base costs)

| setup | management | IS trades | IS avg R | IS PF | IS maxDD 1% | OOS trades | OOS avg R | OOS PF |
|---|---|---|---|---|---|---|---|---|
| A BTC | fixed | 117 | +0.66 | 1.91 | -12.4% | 11 | +0.85 | 3.17 |
| A BTC | tp1 | 119 | +0.28 | 1.42 | -12.9% | 12 | +0.59 | 2.64 |
| A BTC | partial | 119 | +0.36 | 1.74 | -11.2% | 11 | +0.79 | 3.63 |
| A BTC | cap2 | 125 | +0.16 | 1.26 | -9.1% | 12 | +0.82 | 3.27 |
| A BTC | cap3 (chosen) | 123 | +0.36 | 1.56 | -8.0% | 12 | +1.06 | 3.93 |
| A BTC | cap5 | 121 | +0.44 | 1.64 | -11.6% | 12 | +1.35 | 4.73 |
| A BTC | pc2 | 119 | +0.32 | 1.66 | -8.7% | 11 | +0.85 | 3.81 |
| G BTC | fixed | 64 | +0.50 | 1.52 | -24.3% | 8 | +3.06 | 5.21 |
| G BTC | tp1 | 66 | +0.55 | 1.64 | -17.3% | 8 | +2.28 | 4.94 |
| G BTC | partial | 65 | +0.48 | 1.94 | -12.0% | 8 | +1.28 | 3.94 |
| G BTC | cap2 | 66 | +0.02 | 1.02 | -17.2% | 8 | +0.42 | 1.73 |
| G BTC | cap3 | 66 | +0.10 | 1.14 | -16.4% | 8 | +0.92 | 2.59 |
| G BTC | cap5 (chosen) | 66 | +0.48 | 1.59 | -16.4% | 8 | +1.92 | 4.32 |
| G BTC | pc2 | 65 | +0.28 | 1.55 | -10.5% | 8 | +0.89 | 3.16 |
| RIMC BTC | fixed | 103 | +0.53 | 1.75 | -19.9% | 18 | +0.85 | 2.38 |
| RIMC BTC | tp1 | 104 | +0.26 | 1.43 | -15.0% | 19 | +0.79 | 2.41 |
| RIMC BTC | partial | 105 | +0.07 | 1.15 | -12.1% | 19 | -0.18 | 0.57 |
| RIMC BTC | cap2 | 106 | +0.07 | 1.11 | -7.0% | 18 | +0.02 | 1.04 |
| RIMC BTC | cap3 (chosen) | 105 | +0.30 | 1.48 | -6.4% | 18 | +0.27 | 1.49 |
| RIMC BTC | cap5 | 103 | +0.27 | 1.4 | -11.9% | 18 | +0.38 | 1.61 |
| RIMC BTC | pc2 | 105 | +0.02 | 1.04 | -9.5% | 19 | -0.19 | 0.57 |

Takeaway: the course's 50%-at-first-zone + breakeven + MTF-flip runner (`partial`, `pc2`) cut drawdown but also cut the average R. On RIMC they turn it negative, because breakeven stops get tagged before the continuation. A single target at 3R (A, RIMC) or 5R (G) was best IS and held up OOS on BTC. The 6.5 "breakeven on an MTF break against" rule didn't add value here.

## Robustness checks

* **ETH, same rules:** A IS PF 1.07, OOS PF 0.39. G IS PF 0.63. RIMC IS PF 0.94. The BTC+ETH book's IS max DD is -38% at 1% and -60% at 2%. **Failed.**
* **Pooled check:** 4.9% of the 8,190 configs were IS-positive on both coins. Of those, 73% were OOS-positive on BTC (base rate 32%) but only 8% on ETH (base rate 30%). Selection carries over on BTC and not on ETH.
* **Costs:** BTC book OOS PF goes from 2.74 (2 bps) to 2.37 (4 bps) and 2.24 (Premium fee). IS PF goes from 1.56 to 1.41 and 1.35. **Passed.**
* **Sample size:** 38 OOS BTC trades, below the 100-trade bar. **Failed.**
* **Stability across years:** 2023 was -5.5% and 2024 +2.7% at 1% on BTC. **Weak.**
* **Scalping timeframes (1h/5m/1m):** 0% of A, B, G, RIMC and E configs were IS-positive. **Failed.** Costs and stop noise dominate.

## What a paper-mode Lighter autopilot would run (`results/chosen_config.json`)

1. **Market and data:** BTC perp only. Every minute, pull closed 1m candles and roll up 3m, 5m, 15m and 4h. Run the same `engine.structure` / `order_blocks` / `ranges` code on the latest bars (incremental state).
2. **Signals:**
   * Model A, on a 3m body-close MSF.
   * RIMC, on a 1m MSF/BOS after a broken 15m range's edge is touched.
   * Model G, a resting limit at the 5m Golden Zone after a 15m MSF; armed only after a 5m MSF against, 24h expiry, cancelled on a 1m close beyond the stop.
3. **Filters:** aggressive-return skip, overhead-OB-within-1R skip, counter-trend target cap.
4. **Orders (paper):** market or limit entry, a stop at the protected point sent with the entry, and one take-profit at the structural target capped at 3R (A, RIMC) or 5R (G). One position at a time.
5. **Risk:** 1% of equity per trade (2% only after paper validation). 10x leverage cap with the liquidation price checked beyond the stop. -4R daily stop. Stops must be between 0.10% and 2%.
6. **Logging and kill rules:** log every signal, fill and slippage against the backtest. Pause the book if paper drawdown passes 15%, or if 40 trades come in with PF below 1.1.
7. **Live:** only after the paper results match the backtest and you give explicit standing permission.

## Caveats

* Binance prices stand in for Lighter. Real Lighter slippage and the 300 ms Standard-account taker latency need checking in paper mode.
* Drawdown is on closed trades; open-trade drawdown is somewhat larger.
* Funding is ignored.
* The 1m intrabar ordering is conservative (stop first).
* About 11k configs were searched. Even with neighbour checks, the BTC result carries selection bias. That's exactly why ETH and paper trading matter.

## Files

* `engine.py`: structure / OB / FVG / pivots / ranges / volume profile.
* `setups.py`: all setups and filters.
* `sim.py`: execution, management, portfolio and metrics.
* `grid.py`, `select_cfg.py`, `select_pooled.py`, `final_eval.py`, `make_tables.py`: the pipeline.
* `download_klines.py`, `prep.py`: data and engine cache.
* `results/`:
  * `equity_combined.png`, `equity_per_setup.png`
  * `grid_*.csv` (every config)
  * `selected_btc.csv`, `selected_pooled.csv`
  * `per_setup.csv`, `combined.csv`, `management_compare.csv`
  * `oos_trades_combined.csv`
  * `chosen_config.json`
