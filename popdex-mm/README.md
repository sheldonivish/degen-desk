# PopDEX BTC market maker (volume bot)

Keeps one small post-only bid and one ask on PopDEX BTCUSDT perps, leans its quotes against its own inventory and
takes small spreads to build **volume**. It is a cost centre, not a profit engine: on BTC the spread is usually
tighter than the maker fee, so expect to pay roughly the maker fee plus small adverse-selection losses
(about $8 to $35 per $100k of volume depending on VIP tier and volatility). Not financial advice.

## Modes
- **shadow** (default, `config.json` mode "shadow"): public WebSocket feed only, simulated queue-aware fills, no key.
- **live**: `mode: "live"` **and** env `POPDEX_LIVE=1` (systemd drop-in `live.conf`). Anything else refuses to start.

Path to live, one owner "yes" per step: shadow 24-48 h -> agent key approved by the owner (`live_prep/APPROVE_AGENT.md`)
-> one tiny test order placed and cancelled (`test_order.py`) -> live with a volume target and a cost cap.

## Live guardrails (shared account safe)
- Post-only quotes (tif 4); tick 1.0, lot 0.0001 BTC, $10 min notional checked before every send.
- clientOrderId is **ASCII text** `DDMM<ms hex><random hex>`, zero-padded to 32 bytes (raw bytes are rejected on-chain).
- Touches only its own DDMM orders. Never cancelAll / closeAll, never reduce-only (one-way accounts net per symbol).
- Fills come from the exchange (order history + open orders, filledQty deltas), not from the WebSocket guess.
- Reconciles the account BTC position vs its own ledger every 30 s: 2 mismatches -> pause (a manual BTC trade).
- Margin floor (`min_avail_margin_usd`), daily loss cap, `run_cost_cap_usd` (halt), `volume_target_usd`
  (cancel quotes, unwind own inventory with post-only orders, then DONE), STOP file, SIGTERM cancels own quotes.

## Files
`mm.py` engine · `live.py` live executor + guards · `live_prep/adapter.py` signing (agent key, ms-timestamp nonce,
gas price 0) · `live_prep/order_params.py` orderParams packer · `live_prep/approve_agent.py` agent key + approval page ·
`test_order.py` one-time test order · `config.example.json` · `../vps/systemd/degen-popdex-mm.service` + `popdex-mm-live.conf`.

Setup on the server: `python3 -m venv .venv && .venv/bin/pip install websockets web3 eth-account`, copy
`config.example.json` to `config.json`, start the service in shadow mode, read `data/status.json`.
Fee math: cost per $100k = 100000 x maker_fee + markout loss. Keep `data/rec_*.jsonl` recordings 7 days (cron in `../vps/`).

## v9: lessons from the $2M "Rainbow" run (Dec 2026)
A second account ran this bot to **$2.0M volume for about $339 all-in (about $17 per $100k, fees about $201)** at
order_usd 600, offset 3 ticks, inv cap $1,500. What changed in the code, and why:
- **Unwind-on-halt (`pause_unwind`, `unwind_force_after_s`, `unwind_ioc_slip_ticks`):** a halt or DONE never leaves a
  position open. It cancels quotes, quotes post-only only on the reducing side until flat, then after 30 min (default)
  sends one limit IOC close (never reduce-only, own inventory only). Non-halt pauses (margin floor, poll errors, manual
  mismatch excepted) also keep one reducing-side post-only quote instead of pulling both sides.
- **Inventory cap uses the larger of the bot's ledger and the exchange position**, and **`presync_before_add`** re-reads
  fills before any order that would add inventory. Before this, ledger lag during rate limits let inventory overshoot and
  a margin-floor pause left a 0.04 BTC long sitting.
- **Ledger resync:** a persistent (> 60 s, no own orders resting) mismatch between ledger and exchange resyncs the ledger to
  the exchange instead of pausing forever. Final reconcile after DONE.
- **Trend guard (`trend_guard_usd` 8 over `trend_guard_window_s` 10, hold 3 s):** a fast one-way move pulls only the
  side that would add inventory; the reducing side keeps quoting. Off when unset.
- **Volatility pause (`vol_pause_usd`, `vol_window_s`, `vol_cooldown_s`):** pauses both sides on a sharp move; known gap:
  a position can sit for a few minutes during it.
- **HTTP 429 handling:** rate limits count per IP. `poll_s` 5, `peer_poll_s` 6, `live_poll_err_pause_after` 4 (pause only
  after 4 failed polls in a row), and a poll-error pause clears on the next good poll. This roughly doubled throughput
  (about $45k/h to $95-125k/h).
- **Confirmed cancels** (`live.py`): a cancel counts only once the exchange shows the order terminal; re-sent while it is
  live or unclear (fixes a double-sell when a cancel landed before its place).
- **Peer guard (`peer_account`, optional):** when two bots run on two accounts, avoid crossing the other account's DDMM
  quotes. Set null when only one runs.
- **Cost controls:** `run_cost_cap_usd` (halt), `hard_cap_mult`, `cost_per_100k_cap_usd`, `daily_loss_pct` against
  `mm_alloc_usd`. Telegram alerts on halt, unwind and DONE (`telegram_chat_id`, token from env or `secrets/telegram.env`).
- Owner rules that shaped it: never cancelAll / closeAll / reduce-only on a shared account, cancel only own DDMM orders,
  never touch the owner's manual positions, halts are the owner's call, and never leave a position open on halt or pause.
