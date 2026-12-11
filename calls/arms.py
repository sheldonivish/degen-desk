#!/usr/bin/env python3
"""Degen Desk armed retest watcher (VPS). Approved by owner 2026-10-22.

The box tracker drops arm files into /opt/degen-desk/calls/arms/<id>.json:
 {"id","symbol":"BTC|XAU","side":"long|short","break_level","band_pct":0.05,"stop","tp1","tp2",
  "expiry":ISO (<=60 min),"risk":0.01,"min_r":2,"reasoning":"...","dry_run":false}
Every 3 s it reads the OKX last price (same reference as calls). It fires only when price is back inside
the retest band around break_level (short: break_level*(1-band) <= px <= stop side; long mirrored), price has
not passed the stop or TP1, and R = |tp1-px|/|stop-px| >= min_r at that price. Firing = an executor inbox
"open" message (entry = px, risk capped at 1% via risk_override), a post to both Telegram groups with the
reasoning, and a line in calls/arms_fired.jsonl that the box imports into open_calls.json.
Expired arms move to arms/expired/ silently. dry_run arms do everything except the inbox message and Telegram.

Owner-approved Oct 23: before posting, skip (do not Telegram / do not inbox) when the account already has a
position on that market, the autopilot holds BTC, another call is active, or the executor is halted/paused.
"""
import json, time, urllib.request, uuid, sys, os
from datetime import datetime, timezone, timedelta
from pathlib import Path
HOME = Path(os.environ.get("AUTOPILOT_HOME", "/opt/degen-desk")); CD = HOME / "calls"; ARMS = CD / "arms"
FIRED = CD / "arms_fired.jsonl"; LOG = CD / "arms_log.jsonl"; INBOX = CD / "inbox"
OKX = {"BTC": "BTC-USDT-SWAP", "XAU": "XAU-USDT-SWAP"}
# Telegram chat ids to post fired arms to: env ARMS_CHATS="-100...,-100..." (empty = no posts)
CHATS = [int(x) for x in os.environ.get("ARMS_CHATS", "").split(",") if x.strip()]
TERMINAL = {"closed", "cancelled", "expired", "skipped", "invalidated", "rejected", "vanished", "killed"}
sys.path.insert(0, str(HOME))
_conflict_told = set()

def iso(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def log(ev, **kw):
    with open(LOG, "a") as f: f.write(json.dumps({"ts": iso(), "event": ev, **kw}) + "\n")

def last(sym):
    u = f"https://www.okx.com/api/v5/market/ticker?instId={OKX[sym]}"
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=8) as r: return float(json.load(r)["data"][0]["last"])

def check(a, px):
    """returns (fire, R, why)"""
    side = 1 if a["side"] == "long" else -1
    lvl, stop, tp1 = float(a["break_level"]), float(a["stop"]), float(a["tp1"])
    band = lvl * float(a.get("band_pct", 0.05)) / 100
    if side == -1:
        if px >= stop: return False, None, "beyond stop"
        if px <= tp1: return False, None, "beyond tp1"
        if px < lvl - band: return False, None, "not retested"
        R = (px - tp1) / (stop - px)
    else:
        if px <= stop: return False, None, "beyond stop"
        if px >= tp1: return False, None, "beyond tp1"
        if px > lvl + band: return False, None, "not retested"
        R = (tp1 - px) / (px - stop)
    if R < float(a.get("min_r", 2)): return False, round(R, 2), "R below min"
    return True, round(R, 2), "retest in band"

def conflict(sym):
    """Reason string if we must not fire/post, else None. Mirrors calls_exec.open rejects."""
    try:
        st = json.loads((CD / "state.json").read_text())
        if st.get("halted"): return "executor daily loss halt"
        if st.get("paused"): return "executor drawdown pause"
        for c in (st.get("calls") or {}).values():
            if c.get("symbol") == sym and c.get("status") not in TERMINAL:
                return f"another call already active on {sym}"
    except Exception:
        pass
    if (CD / f"busy_{sym}").exists():
        return f"{sym} marked busy by executor"
    try:
        ap = json.loads((HOME / "state.json").read_text())
        if sym == "BTC" and (ap.get("open_trade") or ap.get("armed_g")):
            return "BTC autopilot holds a trade / resting entry"
    except Exception:
        pass
    try:
        import exchange as X
        cfg = {"account_index": int(os.environ.get("LIGHTER_ACCOUNT_INDEX") or 0), "api_key_index": int(os.environ.get("LIGHTER_API_KEY_INDEX") or 0)}
        p = CD / "config.json"
        if p.exists(): cfg.update(json.loads(p.read_text()))
        ex = X.LighterExchange(cfg["account_index"], cfg["api_key_index"], symbol=sym, allow_send=False)
        pos = (ex.account() or {}).get("position")
        if pos:
            return f"{sym} position already open on the account"
    except Exception as e:
        log("conflict_exchange_error", symbol=sym, error=str(e)[:150])
    return None

def tg(text):
    import notify
    for c in CHATS:
        try: notify.Telegram(c)._send_text(text + "\n\n<i>Auto-traded by Degen Desk · Not financial advice</i>", parse_mode="HTML")
        except Exception as e: log("telegram_failed", chat=c, error=str(e)[:150])

def fire(a, px, R):
    side = a["side"]; dry = bool(a.get("dry_run"))
    exp = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
    msg = {"msg": f"{a['id']}__open__arm{uuid.uuid4().hex[:6]}", "action": "open", "id": a["id"], "symbol": a["symbol"],
           "side": side, "entry": px, "stop": a["stop"], "tp1": a["tp1"], "tp2": a.get("tp2") or a["tp1"],
           "break_level": float(a["break_level"]), "source": "arm",
           "expiry": exp, "test": False, "late": False, "okx_ref": px, "okx_ref_ts": time.time(),
           "risk_override": min(float(a.get("risk", 0.01)), 0.01)}
    rec = {"ts": iso(), "id": a["id"], "fired_px": px, "R": R, "dry_run": dry, "arm": a, "inbox_msg": msg["msg"]}
    if not dry:
        t = INBOX / (msg["msg"] + ".tmp"); t.write_text(json.dumps(msg)); t.rename(INBOX / (msg["msg"] + ".json"))
        tg(f"<b>{a['symbol']} {side.upper()} (armed retest triggered)</b>\nEntry {px:,} · Stop {float(a['stop']):,} · "
           f"TP1 {float(a['tp1']):,}" + (f" · TP2 {float(a['tp2']):,}" if a.get("tp2") else "") +
           f"\nR to TP1 at fill price: {R}R · Risk 1%\n\n<b>Why:</b> {a.get('reasoning','')}")
    with open(FIRED, "a") as f: f.write(json.dumps(rec) + "\n")
    log("fired", id=a["id"], px=px, R=R, dry_run=dry)

def once():
    for d in ("done", "expired"): (ARMS / d).mkdir(parents=True, exist_ok=True)
    prices = {}
    for f in sorted(ARMS.glob("*.json")):
        try: a = json.loads(f.read_text())
        except Exception as e: log("bad_arm", file=f.name, error=str(e)[:100]); f.rename(ARMS / "expired" / f.name); continue
        exp = datetime.fromisoformat(a["expiry"])
        if exp.tzinfo is None: exp = exp.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) >= exp or exp - datetime.now(timezone.utc) > timedelta(minutes=61):
            f.rename(ARMS / "expired" / f.name); log("expired", id=a.get("id")); continue
        if (HOME / "STOP").exists(): continue
        if not a.get("dry_run"):
            why = conflict(a["symbol"])
            if why:
                aid = a.get("id")
                if aid not in _conflict_told:
                    log("skipped_conflict", id=aid, why=why)
                    _conflict_told.add(aid)
                continue
        s = a["symbol"]
        if a.get("dry_run") and "test_px" in a: px = float(a["test_px"])
        else:
            if s not in prices: prices[s] = last(s)
            px = prices[s]
        ok, R, why = check(a, px)
        if ok: fire(a, px, R); f.rename(ARMS / "done" / f.name)

if __name__ == "__main__":
    ARMS.mkdir(parents=True, exist_ok=True); log("start")
    while True:
        try: once()
        except Exception as e: log("loop_error", error=str(e)[:200])
        time.sleep(3)
