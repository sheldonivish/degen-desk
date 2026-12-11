#!/usr/bin/env python3
"""PopDEX BTCUSDT market maker - SHADOW ONLY.
Live public feed (books5 + publicTrade); simulated post-only quotes and
queue-aware fills. No keys, no signing, no orders. Live mode not implemented."""
import asyncio, json, math, os, sys, time, datetime as dt, urllib.request
import warnings; warnings.filterwarnings("ignore", category=DeprecationWarning)
import websockets
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data"); os.makedirs(DATA, exist_ok=True)
CFG = json.load(open(os.path.join(HERE, "config.json")))
LIVE = CFG.get("mode") == "live" and os.environ.get("POPDEX_LIVE") == "1"
if CFG.get("mode") not in ("shadow", "live") or (CFG.get("mode") == "live" and not LIVE):
    sys.exit("Live needs config mode=live AND env POPDEX_LIVE=1. Refusing.")
STOP = os.path.join(HERE, "STOP")
STATE_F = os.path.join(DATA, "state_live.json" if (CFG.get("mode") == "live" and os.environ.get("POPDEX_LIVE") == "1") else "state.json"); STATUS_F = os.path.join(DATA, "status.json")
T = CFG["tick"]; LOT = CFG["lot"]

def utcday(): return dt.datetime.utcnow().strftime("%Y-%m-%d")
def now(): return time.time()
def rnd_lot(q): return math.floor(q / LOT + 1e-9) * LOT

class MM:
    def __init__(s):
        s.bids = []; s.asks = []; s.book_ts = 0; s.last_trade_ts = 0
        s.quotes = {"buy": None, "sell": None}
        st = json.load(open(STATE_F)) if os.path.exists(STATE_F) else {}
        s.inv = st.get("inv", 0.0); s.cash = st.get("cash", 0.0)
        s.fees = st.get("fees", 0.0); s.vol = st.get("vol", 0.0)
        s.maker_vol = st.get("maker_vol", 0.0); s.taker_vol = st.get("taker_vol", 0.0)
        s.nfills = st.get("nfills", 0); s.writes = st.get("writes", 0)
        s.day = st.get("day", utcday()); s.day_start_pnl = st.get("day_start_pnl", None)
        s.halted = st.get("halted", None)
        s.mk = st.get("mk", {str(h): [0.0, 0] for h in CFG["markouts_s"]})
        s.pending_mk = []; s.started = now(); s.events = []; s.paused = None
        s.rec = None; s.rec_day = None; s.msgs = 0
        s.live = None; s.live_fills = []; s.live_guard_reason = None
        if LIVE:
            from live import Live
            s.live = Live(CFG, os.path.join(HERE, "secrets", "agent_key.json"))
            s.live.recorded = st.get("recorded", {})
            n = s.live.cleanup_own()
            if n: print(f"startup: cancelled {n} leftover own DDMM orders", flush=True)
        s.mhist = []; s.vol_until = 0; s.nvolp = 0; s.tg_hist = []; s.tg_buy_until = 0; s.tg_sell_until = 0; s.tg_n = 0
        s.live_closed = []; s.unwinding = st.get("unwinding", False); s.run_started = st.get("run_started", now())
        s.eff_cost_cap = CFG.get("run_cost_cap_usd", 40); s._eff_cost_cap_logged = None
        s._rl = {}; s._hm_cancel_t = 0; s._hm_rec_t = 0; s._unw_chk_t = 0; s._unw_rec_t = 0
        s.reconcile = None; s.unwind_blocked = None; s._bo_until = 0; s._bo_n = 0; s._fail = {"buy": 0, "sell": 0}
        s._mismatch_since = None
        # ---- unwind-on-halt (Rainbow): a halt must never leave a BTC position open ----
        s.unwind_started = st.get("unwind_started", None)      # epoch when the halt-unwind began
        s.unwind_reason = st.get("unwind_reason", None)
        s.unwind_done = st.get("unwind_done", False)           # True once flat after the halt (stay halted, no quoting)
        s.forced_close_sent = st.get("forced_close_sent", False)
        s._uw_poll_t = 0; s._uw_acct = None; s._uw_npend = None; s._uw_mismatch_since = None
        s._prev_halted = s.halted

    # ---------- helpers ----------
    def mid(s):
        if not s.bids or not s.asks: return None
        return (s.bids[0][0] + s.asks[0][0]) / 2
    def pnl(s, m=None):
        m = m or s.mid()
        return None if m is None else s.cash + s.inv * m
    def record(s, kind, **kw):
        d = utcday()
        if d != s.rec_day:
            if s.rec: s.rec.close()
            s.rec = open(os.path.join(DATA, f"rec_{d}.jsonl"), "a"); s.rec_day = d
        s.rec.write(json.dumps({"t": round(now(), 3), "k": kind, **kw}) + "\n"); s.rec.flush()
    def event(s, msg):
        s.events = (s.events + [f"{dt.datetime.utcnow():%H:%M:%S}Z {msg}"])[-20:]
        s.record("event", msg=msg); print(msg, flush=True)
    def event_rl(s, key, msg, every=30):
        t = now()
        if t - s._rl.get(key, 0) >= every: s._rl[key] = t; s.event(msg)
    def save(s):
        json.dump({k: getattr(s, k) for k in ["inv","cash","fees","vol","maker_vol","taker_vol",
                   "nfills","writes","day","day_start_pnl","halted","mk","unwinding","run_started",
                   "unwind_started","unwind_reason","unwind_done","forced_close_sent"]} | ({"recorded": s.live.recorded} if s.live else {}), open(STATE_F + ".tmp", "w"))
        os.replace(STATE_F + ".tmp", STATE_F)

    # ---------- simulated order actions ----------
    def cancel(s, side):
        """Live: the local quote is cleared ONLY when the exchange confirms the order is gone (terminal, or unknown
        and old enough). Anything unclear is treated as still resting. Returns True when no quote remains."""
        q = s.quotes[side]
        if not q: return True
        s.writes += 1
        if s.live and q.get("coid"):
            try: ok = s.live.cancel_confirmed(q["coid"], q.get("t"))
            except Exception as e: ok = False; s.event_rl("cerr" + side, f"LIVE cancel error {e}")
            if not ok:
                q["cancel_unconfirmed"] = now()
                s.event_rl("cunc" + side, f"LIVE cancel NOT confirmed ({side} {q.get('qty')} @ {q.get('px')}); keeping it as live, no replacement")
                return False
        s.quotes[side] = None
        return True
    def cancel_all(s):
        r = [s.cancel(sd) for sd in ("buy", "sell")]
        return all(r)
    def retry_cancels(s, every=3):
        if any(q and q.get("cancel_unconfirmed") for q in s.quotes.values()) and now() - s._hm_cancel_t >= every:
            s._hm_cancel_t = now(); s.cancel_all()
    def _presync_ok(s, side, m=None):
        """marginfix: pull own fills from the exchange right before placing an inventory-ADDING quote; if the refreshed
        inventory (ledger or exchange) plus this order would breach inv_cap_usd, skip the placement. True = skip."""
        m = s.mid()
        if m is None: return False
        try: s.sync_fills()
        except Exception: pass
        cap = CFG["inv_cap_usd"]; order_usd = CFG["order_usd"]
        inv_usd = s._cap_inv() * m
        if side == "buy" and s.inv >= -LOT / 2 and inv_usd + order_usd > cap:
            s.event_rl("pcap", f"CAP guard: skip adding buy, inv ${inv_usd:.0f} + order ${order_usd:.0f} > cap ${cap:.0f}", every=30); return True
        if side == "sell" and s.inv <= LOT / 2 and inv_usd - order_usd < -cap:
            s.event_rl("pcap", f"CAP guard: skip adding sell, inv ${inv_usd:.0f} - order ${order_usd:.0f} < -cap ${cap:.0f}", every=30); return True
        return False

    def place(s, side, px, qty, reduce_only=False):
        book = s.bids if side == "buy" else s.asks
        # post-only: reject if crossing
        if side == "buy" and s.asks and px >= s.asks[0][0]: return
        if side == "sell" and s.bids and px <= s.bids[0][0]: return
        ahead = None
        for p, q in book:
            if abs(p - px) < T / 2: ahead = q; break
        if ahead is None:
            better = (px > book[0][0]) if (book and side == "buy") else (px < book[0][0]) if book else True
            # new price level inside the spread -> front of queue; behind visible depth -> assume huge queue
            ahead = 0.0 if better else (1e9 if len(book) >= 5 and ((side == "buy" and px < book[-1][0]) or (side == "sell" and px > book[-1][0])) else 0.0)
        if s.live: reduce_only = False  # shared one-way account: never reduce-only
        if s.live and now() < s._bo_until:   # 429 backoff: no new placements until it expires (cancels still go through)
            return
        if s.live and CFG.get("presync_before_add", True) and not s.unwinding:
            adds = (side == "buy" and s.inv >= -LOT / 2) or (side == "sell" and s.inv <= LOT / 2)
            if adds and s._presync_ok(side, m=None):
                return
        if s.live:  # guard: never more than one resting own order per side
            if s.quotes[side] is not None:
                s.event_rl("g1" + side, f"GUARD: {side} quote still live locally, refusing a second resting order"); return
            try: clear = s.live.side_clear(side)
            except Exception as e:
                s._fail[side] = now()
                if "429" in str(e): s._bo_n = min(s._bo_n + 1, 5); s._bo_until = now() + min(30, 3 * 2 ** s._bo_n); s.event_rl("bo", f"429 backoff {s._bo_until - now():.0f}s (read)")
                s.event_rl("g2" + side, f"GUARD: could not verify {side} side is clear ({type(e).__name__}); not placing"); return
            if not clear:
                s.event_rl("g3" + side, f"GUARD: own {side} order still resting on exchange (cancel unconfirmed); not placing"); return
        s.writes += 1
        coid = None
        if s.live:
            try: coid = s.live.place(side, px, round(qty, 4))
            except Exception as e:
                s._fail[side] = now()
                if "429" in str(e): s._bo_n = min(s._bo_n + 1, 5); s._bo_until = now() + min(30, 3 * 2 ** s._bo_n); s.event(f"LIVE place error 429 -> backoff {s._bo_until - now():.0f}s")
                else: s.event(f"LIVE place error {e}")
                return
        s._bo_n = max(0, s._bo_n - 1) if now() > s._bo_until + 30 else s._bo_n
        s.quotes[side] = {"coid": coid, "px": px, "qty": round(qty, 4), "ahead": ahead, "ro": reduce_only, "t": now()}

    def fill(s, side, px, qty, maker=True):
        sgn = 1 if side == "buy" else -1
        fee = px * qty * (CFG["maker_fee"] if maker else CFG["taker_fee"])
        s.inv += sgn * qty; s.cash -= sgn * px * qty + fee
        s.fees += fee; s.vol += px * qty; s.nfills += 1
        if maker: s.maker_vol += px * qty
        else: s.taker_vol += px * qty
        t = now()
        for h in CFG["markouts_s"]: s.pending_mk.append((t + h, h, sgn, px))
        s.record("fill", side=side, px=px, qty=qty, maker=maker, fee=round(fee, 6), inv=round(s.inv, 6))
        s.event(f"FILL {'maker' if maker else 'TAKER'} {side} {qty:.4f} @ {px:.1f} inv={s.inv:+.4f}")

    def on_trade(s, px, qty, side):
        if s.live: return  # live fills come from the exchange (own DDMM orders only)
        # aggressor side Sell hits bids (our buy); Buy lifts asks (our sell)
        q = s.quotes["buy"] if side == "Sell" else s.quotes["sell"]
        mine = "buy" if side == "Sell" else "sell"
        if not q: return
        through = px < q["px"] - T/2 if mine == "buy" else px > q["px"] + T/2
        at = abs(px - q["px"]) < T/2
        if through:
            s.fill(mine, q["px"], q["qty"]); s.quotes[mine] = None
        elif at:
            q["ahead"] -= qty
            if q["ahead"] < 0:
                f = rnd_lot(min(q["qty"], -q["ahead"])); q["ahead"] = 0
                if f >= LOT:
                    s.fill(mine, q["px"], f); q["qty"] = rnd_lot(q["qty"] - f)
                    if q["qty"] < LOT or q["qty"] * q["px"] < CFG["min_notional"]: s.quotes[mine] = None

    def on_book(s):
        # a level we were queued at that shrank -> those ahead of us cancelled/filled; keep ahead <= displayed size
        for side, book in (("buy", s.bids), ("sell", s.asks)):
            q = s.quotes[side]
            if not q: continue
            for p, sz in book:
                if abs(p - q["px"]) < T/2:
                    q["ahead"] = min(q["ahead"], sz); break

    # ---------- live reconcile helpers ----------
    def apply_live_events(s):
        for sd, px, q in s.live_fills: s.fill(sd, px, q)
        s.live_fills = []
        for c in s.live_closed:
            for sd in ("buy", "sell"):
                if s.quotes[sd] and s.quotes[sd].get("coid") == c: s.quotes[sd] = None
        s.live_closed = []
    def sync_fills(s):
        """pull fills straight from the exchange now and apply them, so the ledger is true"""
        f, c = s.live.poll()
        s.live_fills += f; s.live_closed += c
        s.apply_live_events()
    def maybe_resync_ledger(s, t, m):
        """If exchange vs ledger mismatch lasts >60s with no pending own orders, snap ledger inv
        to the account position. Preserve volume, fees, and mark-to-market PnL. Log loudly."""
        try:
            s.sync_fills()
            acct = s.live.account_btc_pos(); s.live.last_acct_pos = acct
            npend = s.live.own_open_count()
        except Exception as e:
            s.event_rl("rserr", f"ledger resync check error {type(e).__name__}: {e}")
            return False
        if abs(acct - s.inv) <= LOT * 1.5:
            s._mismatch_since = None
            s.live.mismatch = 0
            s.live_guard_reason = None
            return True
        if npend > 0:
            s._mismatch_since = None
            return False
        if s._mismatch_since is None:
            s._mismatch_since = t
            return False
        if t - s._mismatch_since < 60:
            return False
        old = s.inv
        pnl_before = s.pnl(m)
        s.cash += (old - acct) * m
        s.inv = acct
        s._mismatch_since = None
        s.live.mismatch = 0
        s.live_guard_reason = None
        if s.paused and "position mismatch" in (s.paused or ""):
            s.paused = None
        s.save()
        s.event(f"LEDGER RESYNC: inv {old:+.4f} -> account {acct:+.4f} after 60s mismatch with no pending own orders; cash adjusted to preserve PnL {s.pnl(m):.2f} (was {pnl_before:.2f})")
        return True
    def final_reconcile(s, m):
        """halted/DONE: keep the ledger true, cancel strays (cancel only, never opens anything), flag any stray position"""
        try:
            s.sync_fills()
            n = s.live.own_open_count()
            if n and not (s.quotes["buy"] or s.quotes["sell"]): s.live.cancel_all_own()
            acct = s.live.account_btc_pos(); s.live.last_acct_pos = acct
            n = s.live.own_open_count()
        except Exception as e:
            s.event_rl("frerr", f"final reconcile error {type(e).__name__}: {e}"); return
        diff = acct - s.inv
        residual_ok = abs(acct) * m < CFG["min_notional"]
        stray = abs(diff) > LOT * 1.5 or (s.halted == "DONE" and not residual_ok)
        prev = s.reconcile and s.reconcile.get("stray")
        s.reconcile = {"t_utc": dt.datetime.utcnow().isoformat(timespec="seconds"), "account_btc_pos": round(acct, 6), "ledger_inv": round(s.inv, 6),
                       "diff_btc": round(diff, 6), "open_own_orders": n, "stray": stray}
        if stray and not prev:
            s.event(f"STRAY POSITION FLAG: exchange BTC {acct:+.4f} vs ledger {s.inv:+.4f} (diff {diff:+.4f}), own open orders {n}; not trading, needs a human")
        elif prev and not stray: s.event("stray position flag cleared (exchange matches ledger)")
    def unwind_reconcile(s):
        """before any unwind place: cancel every own live order (confirmed), true-up fills, read the real BTC position.
        -> (ok, exchange_btc_position)"""
        if not s.cancel_all(): return False, None
        if not s.live.cancel_all_own(): return False, None
        s.sync_fills()
        acct = s.live.account_btc_pos(); s.live.last_acct_pos = acct
        return True, acct
    def unwind_want(s, m):
        """live unwind: size from the EXCHANGE position (after reconcile), never from the ledger alone. None = nothing this tick."""
        none = {"buy": None, "sell": None}
        t = now()
        q_led = rnd_lot(abs(s.inv))
        side = "sell" if s.inv > 0 else "buy"; oth = "buy" if side == "sell" else "sell"
        px_want = s.asks[0][0] if side == "sell" else s.bids[0][0]
        r = s.quotes[side]
        good = (r and not s.quotes[oth] and not r.get("cancel_unconfirmed") and abs(r["px"] - px_want) < T
                and abs(r["qty"] - q_led) <= LOT / 2 and q_led * m >= CFG["min_notional"])
        keep = dict(none); keep[side] = (r["px"], r["qty"], False) if r else None
        if good:
            if t - s._unw_chk_t < 5: return keep
            s._unw_chk_t = t
            try:
                s.sync_fills(); acct = s.live.account_btc_pos(); s.live.last_acct_pos = acct
            except Exception as e: s.event_rl("uerr", f"unwind check error {type(e).__name__}"); return keep
            if abs(acct - s.inv) <= LOT * 1.5 and rnd_lot(abs(acct)) == q_led: return keep
        if t - s._unw_rec_t < 1.5: return None
        s._unw_rec_t = t
        try:
            ok, acct = s.unwind_reconcile()
            if ok and abs(acct - s.inv) > LOT * 1.5:   # fills may lag the position: give the ledger a moment
                for _ in range(3):
                    time.sleep(1.0); s.sync_fills(); acct = s.live.account_btc_pos(); s.live.last_acct_pos = acct
                    if abs(acct - s.inv) <= LOT * 1.5: break
        except Exception as e:
            s.event_rl("uerr", f"unwind reconcile error {type(e).__name__}: {e}"); return None
        if not ok:
            s.event_rl("uunc", "unwind: own orders not confirmed gone yet; not placing"); return None
        if abs(acct - s.inv) > LOT * 1.5:
            s.unwind_blocked = f"exchange BTC {acct:+.4f} vs ledger {s.inv:+.4f}: not explained by own fills (manual BTC trade?). Not trading."
            s.event_rl("ublk", "UNWIND BLOCKED: " + s.unwind_blocked)
            s._uw_acct = None
            s.unwind_resync(now(), m)   # persistent (>60s, no own orders) mismatch -> LEDGER RESYNC to the exchange
            return None
        s.unwind_blocked = None
        size = rnd_lot(abs(acct))
        if size * m < CFG["min_notional"]:
            s.cancel_all(); s.halted = "DONE"
            s.final_reconcile(m)
            s.event(f"DONE: volume ${s.vol:,.0f}, pnl {s.pnl():.2f}, exchange BTC {acct:+.4f}, ledger {s.inv:+.4f} (below min order)")
            s.alert(f"DONE. Volume ${s.vol:,.0f}, ledger PnL {s.pnl():.2f}. Exchange BTC {acct:+.4f}, ledger {s.inv:+.4f}.")
            return None
        if s.unwind_started and now() - s.unwind_started >= CFG.get("unwind_force_after_s", 1800) and not s.forced_close_sent:
            s.forced_close(now(), m); return None
        order_qty = rnd_lot(max(CFG["min_order_usd"], min(CFG["max_order_usd"], CFG["order_usd"])) / m)
        if order_qty * m >= CFG["min_notional"]: size = min(size, order_qty)   # chunk the unwind at the normal order size
        w = dict(none)
        if acct > 0: w["sell"] = (s.asks[0][0], size, False)
        else: w["buy"] = (s.bids[0][0], size, False)
        return w
    def halt_maintenance(s, t, m):
        if (s.quotes["buy"] or s.quotes["sell"]) and t - s._hm_cancel_t >= 5: s._hm_cancel_t = t; s.cancel_all()
        if t - s._hm_rec_t >= CFG.get("final_reconcile_s", 30): s._hm_rec_t = t; s.final_reconcile(m)


    def _peer_state(s):
        # Cached DDMM price levels from the main (peer) PopDEX account. Rainbow-only guard.
        nowt = now()
        cache = getattr(s, "_peer_cache", None)
        ttl = float(CFG.get("peer_poll_s", 3))
        if cache and nowt - cache["t"] < ttl:
            return cache
        acct = CFG.get("peer_account")
        if not acct:
            s._peer_cache = {"t": nowt, "ok": True, "bid_ticks": set(), "ask_ticks": set(), "all_ticks": set()}
            return s._peer_cache
        url = f"https://api.popdex.xyz/api/v1/account/{acct}/orders?symbol={CFG['symbol']}&category=Futures"
        try:
            req = urllib.request.Request(url, headers={"Content-Type": "application/json", "User-Agent": "degen-popdex-mm-rainbow/1.0"})
            with urllib.request.urlopen(req, timeout=5) as r:
                data = json.load(r).get("data") or []
            prefix = CFG.get("peer_avoid_client_prefix", "DDMM")
            bids, asks = set(), set()
            for o in data:
                cid = str(o.get("clientOid") or "")
                if not cid.startswith(prefix):
                    continue
                px = float(o.get("price") or 0)
                if px <= 0:
                    continue
                tk = int(round(px / T))
                side = str(o.get("side") or "").lower()
                if side == "buy":
                    bids.add(tk)
                else:
                    asks.add(tk)
            s._peer_cache = {"t": nowt, "ok": True, "bid_ticks": bids, "ask_ticks": asks, "all_ticks": bids | asks}
            if bids or asks:
                s.event_rl("peerlv", f"peer DDMM ticks bids={sorted(bids)} asks={sorted(asks)}", every=60)
        except Exception as e:
            if cache and cache.get("ok") and nowt - cache["t"] < 15:
                return cache
            s._peer_cache = {"t": nowt, "ok": False, "bid_ticks": set(), "ask_ticks": set(), "all_ticks": set(), "err": str(e)}
            s.event_rl("peerfail", f"peer order poll failed ({e}); holding quotes")
        return s._peer_cache

    def apply_peer_guard(s, out):
        # Never rest at or cross the main bot's DDMM price levels. Fail closed if levels are unknown.
        if not CFG.get("peer_account"):
            return out
        st = s._peer_state()
        if not st.get("ok"):
            s.event_rl("peerguard", "peer levels unknown; holding quotes to avoid self-match")
            return {"buy": None, "sell": None}
        occupied = st["all_ticks"]
        peer_asks = st["ask_ticks"]
        peer_bids = st["bid_ticks"]
        if not occupied:
            return out
        bb = s.bids[0][0] if s.bids else None
        ba = s.asks[0][0] if s.asks else None
        max_off = CFG["max_offset_ticks"] * T
        new = dict(out)
        for side in ("buy", "sell"):
            tup = new.get(side)
            if not tup:
                continue
            px, qty, ro = tup
            tk = int(round(px / T))

            def conflicts(tk, side=side):
                if tk in occupied:
                    return True
                if side == "buy" and peer_asks and tk >= min(peer_asks):
                    return True
                if side == "sell" and peer_bids and tk <= max(peer_bids):
                    return True
                return False

            steps = 0
            while conflicts(tk) and steps < CFG["max_offset_ticks"] + 8:
                tk = tk - 1 if side == "buy" else tk + 1
                steps += 1
            px2 = tk * T
            if side == "buy" and bb is not None and px2 < bb - max_off - 1e-12:
                new[side] = None
                s.event_rl("peerbuy", "skipped buy: would rest on or cross peer DDMM")
                continue
            if side == "sell" and ba is not None and px2 > ba + max_off + 1e-12:
                new[side] = None
                s.event_rl("peersell", "skipped sell: would rest on or cross peer DDMM")
                continue
            if conflicts(tk):
                new[side] = None
                s.event_rl("peer" + side, f"skipped {side}: would rest on or cross peer DDMM")
                continue
            if steps:
                s.event_rl("peeradj" + side, f"{side} shifted {steps} tick(s) to avoid peer DDMM", every=60)
            new[side] = (px2, qty, ro)
        return new

    # ---------- strategy ----------
    def _cap_inv(s):
        # marginfix: fills can reach the ledger late (429s), so the cap uses the larger of |ledger| and |exchange| inventory
        acct = getattr(s.live, "last_acct_pos", None) if s.live else None
        if acct is None: return s.inv
        return acct if abs(acct) > abs(s.inv) else s.inv

    def desired(s, m):
        cap = CFG["inv_cap_usd"]; inv_usd = s._cap_inv() * m; ratio = max(-1, min(1, inv_usd / cap))
        skew = -ratio * CFG["skew_ticks_at_cap"] * T
        off = CFG["offset_ticks"] * T
        bb, ba = s.bids[0][0], s.asks[0][0]
        bid = math.floor((m + skew - off) / T) * T; ask = math.ceil((m + skew + off) / T) * T
        bid = min(bid, ba - T); ask = max(ask, bb + T)
        bid = max(bid, bb - CFG["max_offset_ticks"] * T); ask = min(ask, ba + CFG["max_offset_ticks"] * T)
        qty = rnd_lot(max(CFG["min_order_usd"], min(CFG["max_order_usd"], CFG["order_usd"])) / m)
        out = {"buy": (bid, qty, False), "sell": (ask, qty, False)}
        if s.live and not s.unwinding:
            order_usd = qty * m
            if inv_usd + order_usd > cap: out["buy"] = None     # a buy fill would breach the cap: stop adding
            if inv_usd - order_usd < -cap: out["sell"] = None   # a sell fill would breach the cap
            recent = now() - 20
            if inv_usd > 0.4 * order_usd and s._fail["sell"] > recent and not s.quotes["sell"]: out["buy"] = None   # long and cannot place the reducing sell: stop adding
            if inv_usd < -0.4 * order_usd and s._fail["buy"] > recent and not s.quotes["buy"]: out["sell"] = None
        if inv_usd >= cap:   # long at cap: only reduce
            out["buy"] = None; out["sell"] = (max(bb + T, ba - 0*T), rnd_lot(min(qty * 2, s.inv)) or qty, True)
        if inv_usd <= -cap:
            out["sell"] = None; out["buy"] = (min(ba - T, bb), rnd_lot(min(qty * 2, -s.inv)) or qty, True)
        # cost20 trend guard: pull ONLY the side that a fast move is running over, and only when quoting it would ADD inventory.
        # The reducing side keeps quoting. Off when trend_guard_usd is not set.
        tgu = CFG.get("trend_guard_usd")
        if tgu and s.live and not s.unwinding and s.tg_hist:
            tw = CFG.get("trend_guard_window_s", 10); th = CFG.get("trend_guard_hold_s", 3); flat_usd = CFG.get("trend_guard_flat_usd", 70)
            tnow = now(); old = [x for x in s.tg_hist if tnow - x[0] >= tw]
            ref = old[-1][1] if old else s.tg_hist[0][1]
            mv = m - ref
            if mv <= -tgu: s.tg_buy_until = tnow + th      # falling: resting bids get run over
            if mv >= tgu: s.tg_sell_until = tnow + th      # rising: resting asks get run over
            if tnow < s.tg_buy_until and inv_usd > -flat_usd and out.get("buy"):
                out["buy"] = None; s.tg_n += 1; s.event_rl("tgbuy", f"trend guard: bid pulled (mid {mv:+.0f} in {tw}s, inv {s.inv:+.4f}); reducing side keeps quoting", every=60)
            if tnow < s.tg_sell_until and inv_usd < flat_usd and out.get("sell"):
                out["sell"] = None; s.tg_n += 1; s.event_rl("tgsell", f"trend guard: ask pulled (mid {mv:+.0f} in {tw}s, inv {s.inv:+.4f}); reducing side keeps quoting", every=60)
        return s.apply_peer_guard(out)

    def flatten_taker(s, reason):
        if s.live:  # never take/flatten on the shared account: pull own quotes, alert
            s.cancel_all(); s.event(f"LIVE: flatten needed ({reason}); own quotes pulled, MM inv {s.inv:+.4f} left for manual review"); return
        m = s.mid()
        if abs(s.inv) < LOT / 2 or m is None: return
        side = "sell" if s.inv > 0 else "buy"
        px = s.bids[0][0] if side == "sell" else s.asks[0][0]
        s.writes += 1; s.event(f"TAKER FLATTEN ({reason})"); s.fill(side, px, abs(s.inv), maker=False)

    # ---------- unwind-on-halt + alerts (Rainbow) ----------
    def alert(s, msg, key=None):
        """Loud log + data/alerts.log + Telegram (owner's Degen Desk bot) in a background thread. Never logs the token."""
        line = f"{dt.datetime.now(dt.timezone(dt.timedelta(hours=4))):%Y-%m-%d %H:%M:%S} Dubai | {msg}"
        s.event("ALERT: " + msg)
        try:
            with open(os.path.join(DATA, "alerts.log"), "a") as f: f.write(line + "\n")
        except Exception: pass
        def _send():
            try:
                tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
                envf = CFG.get("telegram_env_file", os.path.join(HERE, "secrets", "telegram.env"))
                if not tok and os.path.exists(envf):
                    for ln in open(envf):
                        ln = ln.strip()
                        if ln.startswith("TELEGRAM_BOT_TOKEN="):
                            tok = ln.split("=", 1)[1].strip().strip('"').strip("'")
                chat = CFG.get("telegram_chat_id")
                if not tok or not chat or not CFG.get("telegram_alerts", True):
                    with open(os.path.join(DATA, "alerts.log"), "a") as f: f.write(line + " | telegram not configured\n")
                    return
                import urllib.parse
                body = urllib.parse.urlencode({"chat_id": chat, "text": CFG.get("alert_prefix", "PopDEX MM") + ": " + msg}).encode()
                req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=body)
                with urllib.request.urlopen(req, timeout=10) as r:
                    ok = json.load(r).get("ok")
                with open(os.path.join(DATA, "alerts.log"), "a") as f: f.write(line + f" | telegram sent ok={ok}\n")
            except Exception as e:
                try:
                    with open(os.path.join(DATA, "alerts.log"), "a") as f: f.write(line + f" | telegram error {type(e).__name__}\n")
                except Exception: pass
        threading.Thread(target=_send, daemon=True).start()

    def _uw_read_exchange(s, t, force=False):
        """cached (3s) exchange BTC position + own open order count. Returns (acct, npend) or (None, None)."""
        if force or s._uw_acct is None or t - s._uw_poll_t >= 3:
            try:
                acct = s.live.account_btc_pos(); s.live.last_acct_pos = acct
                npend = s.live.own_open_count()
                s._uw_acct, s._uw_npend, s._uw_poll_t = acct, npend, t
            except Exception as e:
                s.event_rl("uwread", f"unwind: exchange read error {type(e).__name__}")
                return None, None
        return s._uw_acct, s._uw_npend

    def unwind_resync(s, t, m):
        """While halted/unwinding: if ledger inv != exchange BTC for >60s with no own orders pending, snap ledger to exchange.
        Books the difference at the current mid (a manual close near the entry price shows up as ~0 extra PnL)."""
        acct, npend = s._uw_read_exchange(s, t)
        if acct is None: return
        if abs(acct - s.inv) <= LOT * 1.5:
            s._uw_mismatch_since = None; return
        if npend > 0 or s.quotes["buy"] or s.quotes["sell"]:
            s._uw_mismatch_since = None; return
        if s._uw_mismatch_since is None:
            s._uw_mismatch_since = t; return
        if t - s._uw_mismatch_since < 60: return
        old = s.inv; pb = s.pnl(m)
        s.cash += (old - acct) * m
        s.inv = acct
        s._uw_mismatch_since = None
        s.save()
        s.event(f"LEDGER RESYNC (halted): inv {old:+.4f} -> exchange {acct:+.4f} after 60s mismatch, no own orders; PnL {pb:.2f} -> {s.pnl(m):.2f}")

    def _enter_halt_unwind(s, reason):
        if s.unwind_reason == reason and not s.unwind_done: return
        s.unwind_reason = reason; s.unwind_done = False; s.unwind_started = now(); s.forced_close_sent = False
        s._uw_acct = None; s._uw_mismatch_since = None
        s.event(f"UNWIND start ({reason}): halt will quote post-only ONLY on the reducing side until flat (forced IOC after {CFG.get('unwind_force_after_s', 1800) // 60} min)")
        s.alert(f"HALT ({reason}). Ledger inv {s.inv:+.4f} BTC. Unwind-on-halt started: reducing-side post-only quotes only, forced IOC close after {CFG.get('unwind_force_after_s', 1800) // 60} min if still not flat.")

    def halt_unwind_step(s, t, m):
        """halted: cancel the inventory-adding side, keep a post-only reducing quote sized min(order, |exchange pos|)."""
        if s.unwind_reason != s.halted:
            s._enter_halt_unwind(s.halted)
        s.unwind_resync(t, m)
        acct, npend = s._uw_read_exchange(s, t)
        if acct is None:
            s.retry_cancels(); return
        dust = CFG["min_notional"]
        led_flat = abs(s.inv) * m < dust
        ex_flat = abs(acct) * m < dust
        if s.unwind_done and not (ex_flat and led_flat) and not (not ex_flat and npend == 0):
            s.unwind_done = False   # ledger/exchange disagree while marked flat: fall through (resync / unwind)
        if s.unwind_done:
            # stay halted and flat: if a position reappears on the exchange, restart the unwind
            if (s.quotes["buy"] or s.quotes["sell"]) and t - s._hm_cancel_t >= 5: s._hm_cancel_t = t; s.cancel_all()
            if not ex_flat and npend == 0:
                s.unwind_done = False; s.unwind_started = t; s.forced_close_sent = False
                s.event(f"UNWIND restart: exchange BTC {acct:+.4f} reappeared while halted")
            return
        if ex_flat and led_flat:
            if not s.cancel_all(): return
            if npend:
                try: s.live.cancel_all_own()
                except Exception: pass
                s._uw_acct = None; return
            s.unwind_done = True
            el = (t - s.unwind_started) / 60 if s.unwind_started else 0
            s.final_reconcile(m)
            s.save()
            s.event(f"UNWIND flat ({s.halted}): exchange BTC {acct:+.4f}, ledger {s.inv:+.4f} after {el:.1f} min; staying halted, no quotes")
            s.alert(f"UNWIND flat after halt ({s.halted}). Exchange BTC {acct:+.4f}, ledger {s.inv:+.4f}. Bot stays halted with no quotes. Volume ${s.vol:,.0f}.")
            return
        if ex_flat and not led_flat:
            # exchange flat but ledger not: wait for the resync (60s); pull quotes meanwhile
            if s.quotes["buy"] or s.quotes["sell"]: s.cancel_all()
            return
        # exchange has a position -> quote only the reducing side
        red = "sell" if acct > 0 else "buy"; add = "buy" if red == "sell" else "sell"
        if s.quotes[add]: s.cancel(add)
        # forced close after timeout (one IOC, sized to the freshly re-read exchange position)
        if s.unwind_started and t - s.unwind_started >= CFG.get("unwind_force_after_s", 1800) and not s.forced_close_sent:
            s.forced_close(t, m); return
        bb, ba = s.bids[0][0], s.asks[0][0]
        px = ba if red == "sell" else bb
        order_qty = rnd_lot(max(CFG["min_order_usd"], min(CFG["max_order_usd"], CFG["order_usd"])) / m)
        size = rnd_lot(min(order_qty, abs(acct)))
        if size * px < dust:   # too small to quote alone: use the full remaining position if it is above min notional
            size = rnd_lot(abs(acct))
            if size * px < dust:
                if s.quotes[red]: s.cancel(red)
                return
        want = {"buy": None, "sell": None}; want[red] = (px, size, False)
        want = s.apply_peer_guard(want)
        w = want[red]; q = s.quotes[red]
        if w is None:
            if q: s.cancel(red)
            return
        px, qty, ro = w
        if q is None or abs(q["px"] - px) >= T or q["qty"] - qty > LOT / 2:
            if q and not s.cancel(red): return
            s.place(red, px, qty, False)
            if s.quotes[red]:
                s.event_rl("uwq", f"UNWIND quote {red} {qty:.4f} @ {px:.1f} (exchange BTC {acct:+.4f}, ledger {s.inv:+.4f})", every=60)

    def pause_reduce_step(s, t, m, reason):
        """marginfix: while a live-guard pause is active (e.g. available margin below floor), keep ONE post-only quote on the
        reducing side, sized min(order, |exchange position|) so it can never flip; never quote the adding side. No forced IOC."""
        acct, npend = s._uw_read_exchange(s, t)
        if acct is None: return
        dust = CFG["min_notional"]
        disagree = (s.inv > 0) != (acct > 0) and abs(s.inv) * m >= dust
        if abs(acct) * m < dust or disagree:
            # flat, or ledger/exchange disagree on direction: quote nothing while paused
            return
        red = "sell" if acct > 0 else "buy"; add = "buy" if red == "sell" else "sell"
        if s.quotes[add]: s.cancel(add)
        bb, ba = s.bids[0][0], s.asks[0][0]
        px = ba if red == "sell" else bb
        order_qty = rnd_lot(max(CFG["min_order_usd"], min(CFG["max_order_usd"], CFG["order_usd"])) / m)
        size = rnd_lot(min(order_qty, abs(acct)))
        if size * px < dust:
            size = rnd_lot(abs(acct))
            if size * px < dust: return
        want = {"buy": None, "sell": None}; want[red] = (px, size, False)
        want = s.apply_peer_guard(want)
        w = want[red]; q = s.quotes[red]
        if w is None:
            if q: s.cancel(red)
            return
        px, qty, ro = w
        if q is None or abs(q["px"] - px) >= T or q["qty"] - qty > LOT / 2:
            if q and not s.cancel(red): return
            s.place(red, px, qty, False)
            if s.quotes[red]:
                s.event_rl("prq", f"PAUSE-REDUCE quote {red} {qty:.4f} @ {px:.1f} (exchange BTC {acct:+.4f}, ledger {s.inv:+.4f}, pause: {reason})", every=60)

    def forced_close(s, t, m):
        """one limit-IOC order for exactly the remaining exchange position (re-read right before), after cancelling own quotes."""
        if not s.cancel_all(): return
        try:
            if not s.live.cancel_all_own(): s.event_rl("uwfc", "UNWIND forced close: own orders not confirmed gone; retry next tick"); return
            s.sync_fills()
            acct = s.live.account_btc_pos(); s.live.last_acct_pos = acct
        except Exception as e:
            s.event_rl("uwfc", f"UNWIND forced close: exchange read error {type(e).__name__}"); return
        size = rnd_lot(abs(acct))
        if size * m < CFG["min_notional"]:
            s.forced_close_sent = True; return
        side = "sell" if acct > 0 else "buy"
        slip = CFG.get("unwind_ioc_slip_ticks", 20) * T
        px = (s.bids[0][0] - slip) if side == "sell" else (s.asks[0][0] + slip)
        px = round(px / T) * T
        s.forced_close_sent = True   # one shot per halt episode
        try:
            coid = s.live.place_ioc(side, px, size)
            s.writes += 1
            s.event(f"UNWIND forced close: IOC {side} {size:.4f} @ limit {px:.1f} for exchange BTC {acct:+.4f} (halt {s.halted}, {(t - s.unwind_started) / 60:.0f} min unwinding)")
            s.alert(f"UNWIND forced close sent: IOC {side} {size:.4f} BTC, limit {px:.0f} (exchange position {acct:+.4f}), after {(t - s.unwind_started) / 60:.0f} min of post-only unwind. Halt: {s.halted}.")
        except Exception as e:
            s.event(f"UNWIND forced close error {type(e).__name__}: {e}")
            s.alert(f"UNWIND forced close FAILED ({type(e).__name__}). Exchange BTC {acct:+.4f}. Post-only unwind continues; needs a human.")
        s._uw_acct = None
        s.save()

    def step(s):
        t = now(); m = s.mid()
        if m is None: return
        s.tg_hist.append((t, m)); s.tg_hist = [x for x in s.tg_hist if t - x[0] <= max(30, CFG.get('trend_guard_window_s', 10) + 5)]
        # markouts
        keep = []
        for due, h, sgn, px in s.pending_mk:
            if t >= due:
                a = s.mk[str(h)]; a[0] += sgn * (m - px) / px * 1e4; a[1] += 1
            else: keep.append((due, h, sgn, px))
        s.pending_mk = keep
        # day roll
        d = utcday()
        if d != s.day: s.day = d; s.day_start_pnl = s.pnl(); s.halted = None if s.halted == "daily_loss" else s.halted; s.event("UTC day roll")
        if s.day_start_pnl is None: s.day_start_pnl = s.pnl()
        if s.live: s.apply_live_events()   # keep the ledger true even after DONE / halt
        if os.path.exists(STOP):
            if s.halted != "STOP": s.cancel_all(); s.halted = "STOP"; s.event("STOP file -> halted (unwind-on-halt will close any BTC inventory)")
        elif s.halted == "STOP": s.halted = None; s.event("STOP removed -> resume")
        if s.halted:
            if s.live:
                if s.unwind_done and s.unwind_reason == s.halted and t - s._hm_rec_t >= CFG.get("final_reconcile_s", 30):
                    s._hm_rec_t = t; s.final_reconcile(m)
                s.halt_unwind_step(t, m)   # unwind-on-halt: never leave a BTC position open
            return
        if s.unwind_reason is not None and not s.unwinding:
            s.event(f"halt {s.unwind_reason} lifted -> back to normal quoting")
            s.unwind_reason = None; s.unwind_started = None; s.unwind_done = False; s.forced_close_sent = False
        if s.live:
            p = s.pnl()
            cap_ = CFG.get("run_cost_cap_usd", 40)
            rate = CFG.get("cost_per_100k_cap_usd")
            min_vol = CFG.get("cost_rate_min_vol_usd", 20000)
            rate_floor = CFG.get("cost_rate_floor_usd", 3)
            if rate is not None and s.vol >= min_vol:
                cap_ = min(cap_, max(rate_floor, rate * s.vol / 1e5))
            prior_vol = CFG.get("prior_runs_vol_usd"); prior_cost = CFG.get("prior_runs_cost_usd")
            if rate is not None and prior_vol is not None and prior_cost is not None:
                cap_ = min(cap_, rate * (prior_vol + s.vol) / 1e5 - prior_cost)
            s.eff_cost_cap = cap_
            if s._eff_cost_cap_logged is None or abs(cap_ - s._eff_cost_cap_logged) >= 0.10:
                s._eff_cost_cap_logged = cap_
                s.event(f"effective cost cap ${cap_:.2f} (run cap ${CFG.get('run_cost_cap_usd', 40):.0f}, ${rate}/100k after ${min_vol:,.0f}, floor ${rate_floor}, vol ${s.vol:,.0f}, cumulative prior vol ${(CFG.get('prior_runs_vol_usd') or 0):,.0f} cost ${(CFG.get('prior_runs_cost_usd') or 0):.2f})")
            if p is not None and p <= -cap_ * CFG.get("hard_cap_mult", 1.4):
                s.cancel_all(); s.halted = "cost_cap_hard"; s.event(f"HARD COST CAP hit pnl {p:.2f} cap {cap_:.2f} -> halted; unwind-on-halt closes own inv {s.inv:+.4f}"); return
            if p is not None and p <= -cap_ and not s.unwinding:
                s.unwinding = True; s.unwind_started = t; s.forced_close_sent = False; s.cancel_all(); s.event(f"RUN COST CAP hit pnl {p:.2f} cap {cap_:.2f} -> unwinding own inventory post-only, then stop")
                s.alert(f"RUN COST CAP hit (pnl {p:.2f}, cap {cap_:.2f}). Unwinding own inventory post-only, then stop.")
            if not s.unwinding and s.vol >= CFG.get("volume_target_usd", 1e18):
                s.unwinding = True; s.unwind_started = t; s.forced_close_sent = False; s.cancel_all(); s.event(f"VOLUME TARGET reached ${s.vol:,.0f} -> unwinding own inventory")
                s.alert(f"VOLUME TARGET reached ${s.vol:,.0f}. Unwinding own inventory post-only, then stop.")
            r = s.live_guard_reason
            if r and "position mismatch" in r:
                if s.maybe_resync_ledger(t, m):
                    r = s.live_guard_reason
            if r:
                if s.paused != r: s.cancel_all(); s.paused = r; s.event(f"LIVE GUARD pause: {r}")
                else: s.retry_cancels()
                if CFG.get("pause_unwind", True) and "mismatch" not in r:
                    s.pause_reduce_step(t, m, r)   # marginfix: pause still works inventory down on the reducing side
                return
            elif s.paused and s.paused != "stale": s.paused = None; s.event("live guard ok -> resume")
        day_pnl = s.pnl() - s.day_start_pnl
        if day_pnl <= -CFG["daily_loss_pct"] * CFG["equity_usd"]:
            s.cancel_all(); s.halted = "daily_loss"
            s.event(f"DAILY LOSS CAP hit {day_pnl:.2f} -> halted until UTC day roll; unwind-on-halt closes any BTC inventory"); return
        stale = t - s.book_ts > CFG["stale_sec"]
        if stale:
            if s.paused != "stale": s.cancel_all(); s.paused = "stale"; s.event("feed stale -> quotes pulled")
            elif s.live: s.retry_cancels()
            return
        elif s.paused == "stale": s.paused = None; s.event("feed ok -> resume")
        if not s.live and abs(s.inv * m) >= CFG["inv_cap_usd"] * CFG["hard_flatten_mult"]:
            s.cancel_all(); s.flatten_taker("hard inventory cap")
        # volatility pause: pull quotes when mid moved >= vol_pause_usd within vol_window_s (fills there were the costly ones)
        s.mhist.append((t, m)); s.mhist = [x for x in s.mhist if t - x[0] <= CFG.get("vol_window_s", 10)]
        if not s.unwinding and CFG.get("vol_pause_usd"):
            ms = [x[1] for x in s.mhist]
            if max(ms) - min(ms) >= CFG["vol_pause_usd"]:
                if t >= s.vol_until: s.nvolp += 1
                s.vol_until = t + CFG.get("vol_cooldown_s", 15)
            if t < s.vol_until:
                if s.quotes["buy"] or s.quotes["sell"]: s.cancel_all()
                return
        want = s.desired(m)
        if s.unwinding and s.live:
            want = s.unwind_want(m)
            if want is None: return
        elif s.unwinding:
            q_abs = rnd_lot(abs(s.inv))
            if q_abs * m < CFG["min_notional"]:
                s.cancel_all(); s.halted = "DONE"
                s.event(f"DONE: volume ${s.vol:,.0f}, pnl {s.pnl():.2f}, residual inv {s.inv:+.4f} (below min order)"); return
            want = {"buy": None, "sell": None}
            if s.inv > 0: want["sell"] = (s.asks[0][0], q_abs, False)
            else: want["buy"] = (s.bids[0][0], q_abs, False)
        for side in ("buy", "sell"):
            w = want[side]; q = s.quotes[side]
            if w is None:
                if q: s.cancel(side)
                continue
            px, qty, ro = w
            thr = 1 if s.unwinding else CFG["requote_ticks"]
            if q is None or abs(q["px"] - px) >= thr * T or q["ro"] != ro or (s.unwinding and abs(q["qty"] - qty) > LOT / 2):
                if q and not s.cancel(side): continue   # cancel unconfirmed: it may still be live, do not add a second order
                s.place(side, px, qty, ro)

    def status(s):
        m = s.mid(); p = s.pnl(m); up = now() - s.started
        quota = CFG["write_quota_base"] + int(s.vol)
        st = {
            "mode": "LIVE" if LIVE else "SHADOW (simulated fills, no orders)", "symbol": CFG["symbol"], "updated_utc": dt.datetime.utcnow().isoformat(timespec="seconds"),
            "uptime_s": int(up), "feed_msgs": s.msgs, "book_age_s": round(now() - s.book_ts, 1),
            "mid": m, "best_bid": s.bids[0] if s.bids else None, "best_ask": s.asks[0] if s.asks else None,
            "quotes": s.quotes, "inventory_btc": round(s.inv, 6), "inventory_usd": round(s.inv * m, 2) if m else None,
            "pnl_usd": round(p, 4) if p is not None else None, "pnl_ex_fees_usd": round(p + s.fees, 4) if p is not None else None,
            "day_pnl_usd": round(p - s.day_start_pnl, 4) if p is not None and s.day_start_pnl is not None else None,
            "fees_usd": round(s.fees, 4), "volume_usd": round(s.vol, 2), "maker_volume_usd": round(s.maker_vol, 2),
            "taker_volume_usd": round(s.taker_vol, 2), "fills": s.nfills,
            "cost_per_100k_usd": round(-p / s.vol * 1e5, 2) if s.vol > 0 and p is not None else None,
            "fee_per_100k_usd": round(s.fees / s.vol * 1e5, 2) if s.vol > 0 else None,
            "markout_bps_avg": {h: (round(a[0] / a[1], 3) if a[1] else None, a[1]) for h, a in s.mk.items()},
            "writes_used_est": s.writes, "write_quota_est": min(quota, 500000),
            "writes_per_hour": round(s.writes / max(up, 1) * 3600, 1),
            "halted": s.halted, "paused": s.paused, "final_reconcile": s.reconcile, "stray_position_flag": bool(s.reconcile and s.reconcile.get("stray")), "unwind_blocked": s.unwind_blocked, "halt_unwind": {"reason": s.unwind_reason, "done_flat": s.unwind_done, "started_utc": dt.datetime.fromtimestamp(s.unwind_started, dt.timezone.utc).isoformat(timespec="seconds") if s.unwind_started else None, "forced_close_sent": s.forced_close_sent}, "vol_pauses": s.nvolp, "vol_paused_now": now() < s.vol_until, "events": s.events[-10:],
            "live": {"order_usd": CFG["order_usd"], "volume_target_usd": CFG.get("volume_target_usd"),
                     "progress_pct": round(100 * s.vol / CFG["volume_target_usd"], 2) if CFG.get("volume_target_usd") else None,
                     "run_hours": round((now() - s.run_started) / 3600, 3),
                     "vol_per_hour": round(s.vol / max((now() - s.run_started) / 3600, 1e-6), 0),
                     "eta_hours": round((CFG["volume_target_usd"] - s.vol) / max(s.vol / max((now() - s.run_started) / 3600, 1e-6), 1e-6), 1) if CFG.get("volume_target_usd") and s.vol > 0 else None,
                     "unwinding": s.unwinding, "run_cost_cap_usd": CFG.get("run_cost_cap_usd"),
                     "effective_cost_cap_usd": round(s.eff_cost_cap, 2) if getattr(s, "eff_cost_cap", None) is not None else None,
                     "account_btc_pos": s.live.last_acct_pos, "open_own_orders": len(s.live.open),
                     "sends": s.live.sends, "rejected_or_lost": s.live.send_errors} if s.live else None,
        }
        json.dump(st, open(STATUS_F + ".tmp", "w"), indent=1, default=str); os.replace(STATUS_F + ".tmp", STATUS_F)
        s.save()

    # ---------- feed ----------
    async def run(s):
        sub = {"op": "subscribe", "args": [
            {"category": "Futures", "topic": "books5", "symbol": CFG["symbol"]},
            {"category": "Futures", "topic": "publicTrade", "symbol": CFG["symbol"]}]}
        backoff = 1
        while True:
            try:
                async with websockets.connect(CFG["ws_url"], ping_interval=None, max_size=2**22, open_timeout=15) as ws:
                    await ws.send(json.dumps(sub)); s.event("ws connected + subscribed"); backoff = 1
                    async def pinger():
                        while True: await asyncio.sleep(20); await ws.send("ping")
                    pt = asyncio.create_task(pinger())
                    try:
                        async for raw in ws:
                            if raw == "pong": continue
                            s.msgs += 1
                            try: msg = json.loads(raw)
                            except Exception: continue
                            arg = msg.get("arg", {}); topic = arg.get("topic"); data = msg.get("data")
                            if msg.get("event"):
                                if msg.get("event") == "error": s.event(f"ws error {msg}")
                                continue
                            if topic == "books5" and isinstance(data, dict):
                                s.bids = [(float(p), float(q)) for p, q in data.get("b", [])]
                                s.asks = [(float(p), float(q)) for p, q in data.get("a", [])]
                                s.book_ts = now(); s.on_book()
                                if s.snap_due(): s.record("top", b=s.bids[:1], a=s.asks[:1])
                            elif topic == "publicTrade" and isinstance(data, list):
                                for tr in data:
                                    s.on_trade(float(tr["price"]), float(tr["size"]), tr.get("side"))
                                    s.last_trade_ts = now()
                    finally: pt.cancel()
            except Exception as e:
                s.event(f"ws disconnected: {type(e).__name__} {str(e)[:120]}")
            await asyncio.sleep(backoff); backoff = min(backoff * 2, 30)

    _ls = 0
    def snap_due(s):
        if now() - s._ls >= CFG["snap_every"]: s._ls = now(); return True
        return False

    async def loop(s):
        last = 0
        while True:
            await asyncio.sleep(0.2)
            try:
                s.step()
                if now() - last >= CFG["status_every"]: s.status(); last = now()
            except Exception as e: s.event(f"step error {type(e).__name__}: {e}")

async def live_poll(m):
    while True:
        await asyncio.sleep(CFG.get("poll_s", 2))
        try:
            f, c = await asyncio.to_thread(m.live.poll)
            m.live_fills += f; m.live_closed += c
            g = await asyncio.to_thread(m.live.guards, m.inv)
            if g != "keep": m.live_guard_reason = g
            elif str(m.live_guard_reason or "").startswith("live poll error"): m.live_guard_reason = None
            m._lp_err_n = 0
        except Exception as e:
            # 429/poll error: tolerate a few in a row (stale-feed pause still protects); pause only if persistent
            m._lp_err_n = getattr(m, "_lp_err_n", 0) + 1
            lim = int(CFG.get("live_poll_err_pause_after", 4))
            if m._lp_err_n >= lim:
                m.live_guard_reason = f"live poll error {type(e).__name__} x{m._lp_err_n}"
            m.event_rl("lperr", f"live poll error {type(e).__name__} ({m._lp_err_n} in a row; pausing after {lim})", every=30)

async def main():
    m = MM(); m.event("start " + ("LIVE" if LIVE else "SHADOW"))
    if LIVE:
        import signal
        def _term(*a):
            try: m.cancel_all(); m.status(); print("SIGTERM: own quotes cancelled", flush=True)
            finally: os._exit(0)
        signal.signal(signal.SIGTERM, _term)
    await asyncio.gather(m.run(), m.loop(), *([live_poll(m)] if LIVE else []))

if __name__ == "__main__":
    asyncio.run(main())
