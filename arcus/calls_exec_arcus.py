#!/usr/bin/env python3
"""Degen Desk call executor for Arcus (BTC-USD only): the same BTC calls the Lighter executor trades, placed live on Arcus.

Source: the Lighter executor's inbox (/opt/degen-desk/calls/inbox + done/, read-only, never moved) plus a private
Arcus-only inbox (/opt/arcus-desk/calls/inbox, for tests). Acks go to /opt/arcus-desk/calls/ack/<msg>.json.
Arcus waits until Lighter has acked the same message (max 60 s) so the combined risk ledger already includes the
Lighter call when Arcus sizes.

Per call: two entryTpsl bundles (half -> TP1, half runner -> TP2), each = GTT limit entry + sized reduce-only SL
(MARKET, worst price 0.5% beyond) + sized TP (LIMIT). A TP that Arcus rejects (wrong side of the oracle) is added
right after the fill (partialTpsl). Levels are shifted by (Arcus mid - live OKX price). No break-even move.
Size = min(1% of Arcus equity, combined Arcus+Lighter open-risk budget 2%) / (stop distance + 4 bp fee buffer),
capped at 7x effective leverage and a $40 free-margin floor (headroom below the 10x exchange leverage).
Conflict rule: one position on the account. A call is skipped if the Arcus autopilot holds a trade or a resting
entry; while a call is active this writes calls/busy_BTC and the (patched) autopilot opens nothing new.
Guards: /opt/arcus-desk/STOP or calls/STOP (cancel + flatten calls), autopilot pause/daily stop, own -3% UTC-day
loss stop and -10% drawdown pause, expiry cancel, cancel when price tags TP1 before the fill.
Telegram: FILLED / TP1 HIT / TP2 HIT / STOPPED / not placed -> Degen desk only.
"""
import json, os, sys, time, traceback, urllib.request
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.environ.get("AUTOPILOT_HOME", "/opt/arcus-desk"))
CD = HOME / "calls"
LHOME = Path(os.environ.get("LIGHTER_HOME", "/opt/degen-desk"))
LCD = LHOME / "calls"
INBOX, DONE, ACK = CD / "inbox", CD / "done", CD / "ack"
STATE, LOG = CD / "state.json", CD / "log.jsonl"
sys.path.insert(0, str(HOME))

HARD_RISK = 0.01            # user's hard max per trade on Arcus
CFG = dict(risk=0.01, combined_cap=0.02, eff_lev_cap=7.0, exchange_leverage=10, margin_floor_usd=40.0,
           fee_buffer_bps=4.0, daily_loss=0.03, drawdown=0.10, max_basis_pct=0.3, stop_worst_pct=0.5,
           lighter_wait_s=60, reserve_wait_s=12, poll_s=10, idle_equity_s=60, chat_id=None,
           okx="BTC-USDT-SWAP", default_expiry_s=7200)
_p = CD / "config.json"
if _p.exists():
    CFG.update(json.loads(_p.read_text()))
CFG["risk"] = min(float(CFG["risk"]), HARD_RISK)
CFG["combined_cap"] = min(float(CFG["combined_cap"]), 0.02)
CFG["eff_lev_cap"] = min(float(CFG["eff_lev_cap"]), 10.0)
FOOT = "Auto-traded by Degen Desk on Arcus · Not financial advice"
TERMINAL = {"closed", "cancelled", "expired", "skipped", "invalidated", "rejected", "vanished", "killed"}
TERMINAL_L = TERMINAL


def now(): return time.time()
def iso(t=None): return datetime.fromtimestamp(t or now(), timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _redact(s):
    s = str(s)
    for n in ("ARCUS_SIGNING_KEY", "LIGHTER_API_PRIVATE_KEY", "LIGHTER_ETH_PRIVATE_KEY", "TELEGRAM_BOT_TOKEN", "TG_BOT_TOKEN"):
        v = os.environ.get(n)
        if v and len(v) > 8:
            s = s.replace(v, "[REDACTED]").replace(v.removeprefix("0x"), "[REDACTED]")
    return s


def log(ev, **kw):
    line = _redact(json.dumps({"ts": iso(), "event": ev, **kw}, default=str))
    with open(LOG, "a") as f: f.write(line + "\n")
    print(line, flush=True)


# ====================================================================== exchange ops (thin, mockable)
class ArcusOps:
    """Everything the executor needs from Arcus. The mock in tests implements the same methods."""
    def __init__(self, ex):
        self.ex = ex; self.meta = ex.meta

    def keycheck(self): return self.ex.keycheck()
    def account(self): return self.ex.account()
    def open_orders(self): return self.ex.active_orders()
    def mid(self):
        b, a = self.ex.book(); return (b + a) / 2
    def set_leverage(self, lev): return self.ex.set_leverage(lev, "cross")
    def cancel(self, order_id): return self.ex.cancel_order(order_id)
    def close(self, pos): return self.ex.close_position(pos)
    def position_stop(self, pos, trig, worst): return self.ex.place_stop(pos, trig, worst)

    def history(self, limit=60):
        """{clientId: {status, filled, size, avg, tpsl, order_id}} for recent BTC-USD orders (None on error)."""
        try:
            d = self.ex._get("/v1/orders", address=self.ex.addr, accountIndex=self.ex.ai, market=self.ex.market, limit=limit)
        except Exception as e:
            log("history_failed", error=_redact(e)[:150]); return None
        out = {}
        for o in d.get("orders", []):
            c = o.get("clientId")
            if c and c not in out:
                out[c] = dict(status=str(o.get("status", "")).upper(), filled=float(o.get("filledSize") or 0),
                              size=float(o.get("originalSize") or 0), avg=float(o.get("avgFillPrice") or 0),
                              tpsl=o.get("tpslType"), order_id=o.get("orderId"))
        return out

    def place_bundle(self, side, size, entry, stop, worst, tp, tag):
        """entryTpsl: GTT entry + sized SL (+ sized TP). TP on the wrong side of the oracle -> deferred."""
        X = self.ex
        if not X.allow_send:
            return {"ok": False, "error": "sending disabled"}
        mid = self.mid()
        tp_ok = tp is not None and ((tp > mid) if side == 1 else (tp < mid))
        ts = time.time_ns()
        ids = dict(entry=X.cid(f"{tag}e"), sl=X.cid(f"{tag}s"), tp=X.cid(f"{tag}t"))
        legs = [X._order(ts, side, "LIMIT", "GTT", size, entry, cid=ids["entry"])]
        if tp_ok:
            legs.append(X._order(ts, -side, "LIMIT", "GTT", size, tp, reduce=True, tpsl="TAKE_PROFIT", stop_price=tp, cid=ids["tp"]))
        legs.append(X._order(ts, -side, "MARKET", "IOC", size, worst, reduce=True, tpsl="STOP_LOSS", stop_price=stop, cid=ids["sl"]))
        r = X._post_batch(legs, ts, "entryTpsl")
        rows = (r.get("resp") or {}).get("responses") or []
        st = {str(x.get("clientId", "")): str(x.get("status", "")).upper() for x in rows}
        oid = {str(x.get("clientId", "")): x.get("orderId") for x in rows}
        bad = ("ERROR", "REJECTED")
        ent_ok = ids["entry"] in st and st[ids["entry"]] not in bad
        sl_ok = ids["sl"] in st and st[ids["sl"]] not in bad
        tp_placed = tp_ok and ids["tp"] in st and st[ids["tp"]] not in bad
        out = dict(ok=ent_ok and sl_ok, ids=ids, order_ids=oid, tp_deferred=not tp_placed, http=r.get("http"),
                   statuses=st, error=None if (ent_ok and sl_ok) else _redact(r.get("error") or json.dumps(r.get("resp")))[:300])
        if ent_ok and not sl_ok:                          # never let an entry rest without its stop
            out["unwind"] = self.cancel(oid.get(ids["entry"])) if oid.get(ids["entry"]) else {"ok": False}
            out["error"] = "stop leg rejected - entry cancelled: " + str(out["error"])[:200]
        return out

    def place_partial(self, pos_side, size, tp=None, stop=None, worst=None, tag="cx"):
        """partialTpsl: one sized TP and/or SL for an open position."""
        X = self.ex
        if not X.allow_send:
            return {"ok": False, "error": "sending disabled"}
        ts = time.time_ns(); legs = []; ids = {}
        if tp is not None:
            ids["tp"] = X.cid(f"{tag}t")
            legs.append(X._order(ts, -pos_side, "LIMIT", "GTT", size, tp, reduce=True, tpsl="TAKE_PROFIT", stop_price=tp, cid=ids["tp"]))
        if stop is not None:
            ids["sl"] = X.cid(f"{tag}s")
            legs.append(X._order(ts, -pos_side, "MARKET", "IOC", size, worst, reduce=True, tpsl="STOP_LOSS", stop_price=stop, cid=ids["sl"]))
        r = X._post_batch(legs, ts, "partialTpsl")
        return dict(ok=bool(r.get("ok")), ids=ids, http=r.get("http"), error=r.get("error"))


def tg(text):
    if not CFG.get("chat_id"):
        return
    try:
        import notify
        notify.Telegram(CFG["chat_id"])._send_text(text + f"\n\n<i>{FOOT}</i>", parse_mode="HTML")
    except Exception as e:
        log("telegram_failed", error=_redact(e)[:200])


def okx_price():
    req = urllib.request.Request(f"https://www.okx.com/api/v5/market/ticker?instId={CFG['okx']}", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return float(json.load(r)["data"][0]["last"])


def _read(p):
    try: return json.loads(Path(p).read_text())
    except Exception: return None


def _age(stamp):
    try:
        return now() - datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except Exception:
        return 1e9


def lighter_desk(max_age_s=900):
    """Lighter desk open risk (autopilot + call executor) and equity. Stale/unreadable -> assume its full 2%."""
    out = dict(ok=True, risk=0.0, equity=0.0, parts={})
    stt = _read(LHOME / "status.json"); st = _read(LHOME / "state.json")
    if not stt or not isinstance(st, dict):
        out.update(ok=False); out["equity"] = float((stt or {}).get("equity") or 400.0)
        out["parts"]["unreadable_assumed"] = 0.02 * max(out["equity"], 400.0)
    else:
        out["equity"] = float(stt.get("equity") or 0)
        for k in ("open_trade", "armed_g"):
            if st.get(k): out["parts"]["autopilot_" + k] = float(st[k].get("risk_usd") or 0)
        if _age(stt.get("updated_utc", "")) > max_age_s:
            out["ok"] = False; out["parts"]["stale_assumed"] = 0.02 * out["equity"]
    cs = _read(LCD / "state.json")
    if cs is None and (LCD / "state.json").exists():
        out["ok"] = False; out["parts"]["calls_unreadable_assumed"] = 0.02 * max(out["equity"], 400.0)
    elif cs:
        cr = sum(float(c.get("risk_usd") or 0) for c in (cs.get("calls") or {}).values()
                 if isinstance(c, dict) and str(c.get("status", "")).lower() not in TERMINAL_L)
        if cr: out["parts"]["calls"] = cr
    out["risk"] = sum(out["parts"].values())
    return out


class Exec:
    def __init__(self, ops):
        for d in (CD, INBOX, DONE, ACK): d.mkdir(parents=True, exist_ok=True)
        self.ops = ops; self.M = ops.meta
        self.pending = {}          # msg name -> first seen ts (waiting for the Lighter ack)
        first = not STATE.exists()
        self.st = _read(STATE) or {"calls": {}, "seen": [], "day": None, "day_start": None, "peak": None,
                                   "paused": False, "halted": False}
        if first:                  # baseline: never replay messages that were already in the Lighter folders
            names = [f.stem for d in (LCD / "inbox", LCD / "done") if d.exists() for f in d.glob("*.json")]
            self.st["seen"] = names; log("baseline", ignored=len(names))
        self._eq = None; self._eq_ts = 0
        self.save()

    def save(self):
        self.st["seen"] = self.st["seen"][-3000:]
        t = STATE.with_suffix(".tmp"); t.write_text(json.dumps(self.st, indent=1, default=str)); os.chmod(t, 0o644); t.replace(STATE)
        busy = CD / "busy_BTC"
        if any(c["status"] not in TERMINAL for c in self.st["calls"].values()) or self.st.get("reserving"):
            busy.touch()
        elif busy.exists():
            busy.unlink()

    # ------------------------------------------------------------------ helpers
    def equity(self, fresh=False):
        if fresh or self._eq is None or now() - self._eq_ts > CFG["idle_equity_s"]:
            self._eq = self.ops.account()["equity"]; self._eq_ts = now()
        return self._eq

    def autopilot(self):
        return _read(HOME / "state.json") or {}

    def own_risk(self):
        return sum(float(c.get("risk_usd") or 0) for c in self.st["calls"].values() if c["status"] not in TERMINAL)

    def budget(self, eq):
        """USD risk this call may take: min(1% Arcus equity, combined 2% budget left)."""
        ld = lighter_desk(); ap = self.autopilot()
        ap_risk = sum(float((ap.get(k) or {}).get("risk_usd") or 0) for k in ("open_trade", "armed_g"))
        cap = CFG["combined_cap"] * (eq + ld["equity"])
        left = cap - ld["risk"] - ap_risk - self.own_risk()
        return max(0.0, min(CFG["risk"] * eq, left)), dict(combined_cap_usd=round(cap, 2), lighter_risk_usd=round(ld["risk"], 2),
                                                           lighter_equity=ld["equity"], lighter_ok=ld["ok"],
                                                           arcus_autopilot_risk_usd=round(ap_risk, 2), left_usd=round(left, 2))

    def size_for(self, eq, free, entry, stop):
        """Returns (size, info). 7x effective leverage cap and $40 free-margin floor keep headroom below 10x."""
        M = self.M; dist = abs(entry - stop)
        budget, binfo = self.budget(eq)
        lpu = dist + entry * CFG["fee_buffer_bps"] * 1e-4
        s_risk = budget / lpu
        s_lev = CFG["eff_lev_cap"] * eq / entry
        s_margin = max(0.0, (free - CFG["margin_floor_usd"]) * CFG["exchange_leverage"] / entry)
        size = M.floor_size(min(s_risk, s_lev, s_margin))
        binding = min((s_risk, "risk"), (s_lev, f"{CFG['eff_lev_cap']:g}x leverage cap"), (s_margin, "margin floor"))[1]
        info = dict(budget_usd=round(budget, 4), dist=round(dist, 2), loss_per_unit=round(lpu, 2), size_risk=round(s_risk, 6),
                    size_lev=round(s_lev, 6), size_margin=round(s_margin, 6), binding=binding,
                    risk_usd=round(size * lpu, 4), risk_pct=round(size * lpu / eq * 100, 3) if eq else None,
                    notional=round(size * entry, 2), eff_lev=round(size * entry / eq, 2) if eq else None, **binfo)
        return size, info

    def ours(self, c, orders):
        cids = {v for g in c["groups"] for v in g["ids"].values()} | set(c.get("extra_ids", []))
        return [o for o in (orders or []) if o.get("client_order_index") in cids]

    def cancel_ours(self, c, kinds=None):
        res = []
        for o in self.ours(c, self.ops.open_orders()):
            if kinds and o["kind"] not in kinds: continue
            res.append(self.ops.cancel(o["order_index"]))
        return res

    def ack(self, name, res):
        t = ACK / f".{name}.tmp"; t.write_text(json.dumps(dict(res, msg=name, acked=iso()), default=str)); t.replace(ACK / f"{name}.json")

    # ------------------------------------------------------------------ inbox
    def candidates(self):
        out = []
        for d, own in ((INBOX, True), (LCD / "inbox", False), (LCD / "done", False)):
            if not d.exists(): continue
            for f in sorted(d.glob("*.json")):
                if f.stem in self.st["seen"]: continue
                out.append((f, own))
        return out

    def inbox(self):
        done_now = set()
        for f, own in self.candidates():
            name = f.stem
            if name in done_now: continue
            try:
                m = json.loads(f.read_text()); name = m.get("msg") or name
            except FileNotFoundError:
                continue                                   # moved inbox -> done by the Lighter executor; next pass
            except Exception as e:
                log("bad_message", file=f.name, error=str(e)[:100]); self.st["seen"].append(f.stem); self.save(); continue
            if name in self.st["seen"]:
                continue
            sym = str(m.get("symbol", "")).upper()
            if sym != "BTC":
                res = {"ok": True, "result": f"skipped: {sym or '?'} is not traded on Arcus (BTC only)"}
            else:
                if not own and m.get("action") in ("open", "update"):
                    t0 = self.pending.setdefault(name, now())
                    if not (LCD / "ack" / f"{name}.json").exists() and now() - t0 < CFG["lighter_wait_s"]:
                        continue                           # let Lighter place first so the ledger includes it
                try:
                    res = self.handle(m)
                except Exception as e:
                    res = {"ok": False, "result": _redact(f"{type(e).__name__}: {e}")[:300]}
                    log("handle_error", msg=name, tb=_redact(traceback.format_exc()[-800:]))
            self.pending.pop(name, None)
            self.st["seen"].append(name); done_now.add(name); self.save()
            self.ack(name, res)
            if own:
                try: f.rename(DONE / f.name)
                except FileNotFoundError: pass
            log("message", msg=name, action=m.get("action"), id=m.get("id"), **res)

    def handle(self, m):
        a, cid = m["action"], m["id"]; c = self.st["calls"].get(cid)
        if a == "open":
            if c and c["status"] not in TERMINAL:
                return {"ok": True, "result": f"already active ({c['status']})"}
            return self.open(m)
        if a == "cancel":
            if not c: return {"ok": True, "result": "nothing to cancel (never placed on Arcus)"}
            if c["status"] == "placed":
                if self.ops.account()["position"]:          # a fill raced the cancel: manage it as filled
                    return {"ok": True, "result": "entry already (partly) filled; exchange stop/TP manage it"}
                r = self.cancel_ours(c, kinds={"entry"}); c["status"] = "cancelled"; self.save()
                return {"ok": all(x.get("ok") for x in r), "result": f"cancelled {len(r)} entry order(s) (children cascade)"}
            if c["status"] in ("filled", "tp1") and m.get("close_if_filled"):
                return self.flatten(c, "call closed by tracker")
            if c["status"] in TERMINAL:
                return {"ok": True, "result": f"nothing resting: already {c['status']}"}
            return {"ok": True, "result": f"not cancelled: status {c['status']} (exchange stop/TP manage it)"}
        if a == "update":
            if not c: return self.open(m)
            if c["status"] in TERMINAL:
                return {"ok": True, "result": f"no change applied (status {c['status']})"}
            if c["status"] == "placed":
                if self.ops.account()["position"]:
                    return {"ok": True, "result": "entry already filled; levels not changed"}
                self.cancel_ours(c, kinds={"entry"}); c["status"] = "cancelled"; self.save(); time.sleep(2)
                return self.open(m)
            if c["status"] in ("filled", "tp1") and m.get("stop") and float(m["stop"]) != c["stop_call"]:
                return self.move_stop(c, float(m["stop"]))
            return {"ok": True, "result": f"no change applied (status {c['status']})"}
        return {"ok": False, "result": f"unknown action {a}"}

    def conflict(self):
        """Why the autopilot/account blocks a call right now (None = free)."""
        ap = self.autopilot()
        if ap.get("open_trade") or ap.get("armed_g"):
            return "Arcus autopilot holds a trade / resting entry (one position per account; call skipped)"
        if ap.get("paused"): return "Arcus autopilot paused: " + str(ap.get("pause_reason"))
        if ap.get("day_halted"): return "Arcus daily loss stop active"
        acc = self.ops.account()
        if acc["position"]: return "BTC position already open on Arcus (not ours to stack on)"
        oo = self.ops.open_orders()
        if oo is None: return "cannot read Arcus open orders"
        if any(o["kind"] == "entry" for o in oo): return "another resting BTC entry on Arcus"
        return None

    def open(self, m):
        cid = m["id"]; side = 1 if m["side"] == "long" else -1; test = bool(m.get("test"))
        rec = dict(id=cid, symbol="BTC", side=side, test=test, status="rejected", groups=[], msg=m)
        def reject(why, alert=True):
            rec["why"] = why; self.st["calls"][cid] = rec; self.st.pop("reserving", None); self.save()
            if not test:
                log("ALERT_call_not_placed", id=cid, why=why)
                if alert: tg(f"<b>NOT PLACED on Arcus</b> BTC {m['side']} call\n{why}")
            return {"ok": False, "result": "not placed: " + why}
        if (HOME / "STOP").exists() or (CD / "STOP").exists(): return reject("STOP kill switch present")
        if self.st["paused"]: return reject("Arcus calls 10% drawdown pause active")
        if self.st["halted"]: return reject("Arcus calls 3% daily loss stop active")
        exp = datetime.fromisoformat(m["expiry"]).timestamp() if m.get("expiry") else now() + CFG["default_expiry_s"]
        if exp <= now(): return reject("call already expired", alert=False)
        if any(c["status"] not in TERMINAL for c in self.st["calls"].values()): return reject("another call already active on Arcus BTC")
        why = self.conflict()
        if why: return reject(why)
        # reserve BTC (busy file) so the autopilot stops opening, then re-check after it has seen it
        self.st["reserving"] = cid; self.save()
        time.sleep(CFG["reserve_wait_s"])
        why = self.conflict()
        if why: return reject(why + " (after reserving)")
        # live basis: Arcus mid vs OKX read at the same moment (fallback: box OKX sample if < 120 s old)
        mid = self.ops.mid()
        try:
            ref = okx_price(); src = "okx_live"
        except Exception as e:
            log("okx_failed", error=str(e)[:120])
            if m.get("okx_ref") and m.get("okx_ref_ts") and now() - float(m["okx_ref_ts"]) < 120:
                ref = float(m["okx_ref"]); src = "box_okx_ref"
            else:
                return reject("no reference price for the Arcus-OKX offset")
        b = mid - ref
        if abs(b) / ref * 100 > CFG["max_basis_pct"]: return reject(f"Arcus-OKX basis {b:.1f} too wide")
        M = self.M
        entry = M.px(float(m["entry"]) + b, "down" if side == 1 else "up")
        stop = M.px(float(m["stop"]) + b); tp1 = M.px(float(m["tp1"]) + b); tp2 = M.px(float(m.get("tp2") or m["tp1"]) + b)
        if not ((side == 1 and stop < entry < tp1 <= tp2) or (side == -1 and tp2 <= tp1 < entry < stop)):
            return reject("levels inconsistent")
        if not test and ((side == 1 and (mid <= stop or mid >= tp1)) or (side == -1 and (mid >= stop or mid <= tp1))):
            return reject(f"price {mid} already beyond stop or TP1 on Arcus: call invalid")
        acc = self.ops.account(); eq, free = acc["equity"], acc["free_collateral"]
        size, info = self.size_for(eq, free, entry, stop)
        minsz = max(M.min_base, M.min_quote / entry)
        if size < minsz:
            return reject(f"size {size} below Arcus minimum {minsz:.6f} ({info['binding']}; budget {info['budget_usd']:.2f} USD)")
        h1 = M.floor_size(size / 2); h2 = M.floor_size(size - h1)
        legs = [(h1, tp1, "c1"), (h2, tp2, "c2")] if (h1 >= minsz and h2 >= minsz and tp2 != tp1) else [(size, tp1, "c1")]
        lr = self.ops.set_leverage(CFG["exchange_leverage"])
        if not lr.get("ok"): return reject("setLeverage 10x failed: " + str(lr.get("error"))[:150])
        sw = CFG["stop_worst_pct"] / 100
        worst = M.px(stop * (1 - sw), "down") if side == 1 else M.px(stop * (1 + sw), "up")
        for sz, tp, tag in legs:
            r = self.ops.place_bundle(side, sz, entry, stop, worst, tp, tag)
            log("bundle", id=cid, tag=tag, size=sz, tp=tp, result=r)
            if not r.get("ok"):
                if rec["groups"]: break                    # first half rests fine; trade it alone
                if "GEO_RESTRICTED" in str(r.get("error")):
                    self.st["paused"] = True
                return reject("order rejected by Arcus: " + str(r.get("error"))[:200])
            rec["groups"].append(dict(size=sz, tp=tp, tag=tag, ids=r["ids"], tp_deferred=r["tp_deferred"]))
            time.sleep(1)
        placed = sum(g["size"] for g in rec["groups"]); lpu = info["loss_per_unit"]
        rec.update(status="placed", entry=entry, stop=stop, stop_call=float(m["stop"]), tp1=tp1, tp2=tp2, basis=round(b, 2),
                   basis_src=src, size=placed, size_planned=placed, risk_usd=round(placed * lpu, 4),
                   risk_pct=round(placed * lpu / eq * 100, 3), notional=round(placed * entry, 2), expiry=exp,
                   placed_ts=now(), equity_at_open=eq, sizing=info, worst=worst)
        self.st["calls"][cid] = rec; self.st.pop("reserving", None); self.save()
        time.sleep(3)
        live = self.ours(rec, self.ops.open_orders())
        return {"ok": True, "result": f"Arcus: placed {len(rec['groups'])} bundle(s) {m['side']} BTC {placed} @ {entry} SL {stop} "
                f"TP {tp1}/{tp2} risk {rec['risk_pct']}% ({rec['risk_usd']:.2f} USD, {info['binding']} binding, "
                f"{info['eff_lev']}x), resting orders seen: {len(live)}"}

    def move_stop(self, c, new_stop_call):
        pos = self.ops.account()["position"]
        if not pos: return {"ok": False, "result": "no position to move the stop on"}
        M = self.M; ns = M.px(new_stop_call + c.get("basis", 0)); sw = CFG["stop_worst_pct"] / 100
        worst = M.px(ns * (1 - sw), "down") if pos["side"] == 1 else M.px(ns * (1 + sw), "up")
        old = [o for o in self.ours(c, self.ops.open_orders()) if o["kind"] == "stop"]
        r = self.ops.place_partial(pos["side"], pos["size"], stop=ns, worst=worst, tag="cm")
        if not r.get("ok"): return {"ok": False, "result": "new stop rejected, old stop kept", "detail": r}
        c.setdefault("extra_ids", []).extend(r["ids"].values())
        for o in old: self.ops.cancel(o["order_index"])
        c.update(stop=ns, stop_call=new_stop_call); self.save()
        return {"ok": True, "result": f"stop moved to {ns}"}

    def flatten(self, c, why):
        pos = self.ops.account()["position"]
        r = self.ops.close(pos) if pos else {"ok": True}
        time.sleep(2)
        if pos and self.ops.account()["position"]:
            return {"ok": False, "result": f"flatten failed ({why}); stop/TP left in place", "detail": r}
        self.cancel_ours(c)
        c["status"] = "closed"; c["close_reason"] = why; c["close_ts"] = now(); self.save()
        return {"ok": r.get("ok", False), "result": f"flattened ({why})"}

    # ------------------------------------------------------------------ monitor
    def guards(self):
        active = any(c["status"] not in TERMINAL for c in self.st["calls"].values())
        eq = self.equity(fresh=active); day = iso()[:10]; st = self.st
        if st["day"] != day: st.update(day=day, day_start=eq, halted=False)
        st["peak"] = max(st["peak"] or eq, eq)
        if not st["halted"] and eq <= st["day_start"] * (1 - CFG["daily_loss"]):
            st["halted"] = True; log("ALERT_daily_loss_stop", equity=eq)
        if not st["paused"] and eq <= st["peak"] * (1 - CFG["drawdown"]):
            st["paused"] = True; log("ALERT_drawdown_pause", equity=eq, peak=st["peak"])
            tg(f"<b>Arcus call trading PAUSED</b>: drawdown {eq / st['peak'] - 1:.1%} from peak. Open trades keep their stops.")
        return eq

    def _reason(self, c, hist):
        sl_ids = [g["ids"]["sl"] for g in c["groups"]] + [i for i in c.get("extra_ids", []) if "s-" in i]
        g = c["groups"]
        sl_hit = any((hist.get(i) or {}).get("filled", 0) > 0 for i in sl_ids)
        tp2_hit = len(g) == 2 and any((hist.get(i) or {}).get("filled", 0) > 0 for i in (g[1]["ids"]["tp"], *g[1].get("tp_extra", [])))
        tp1_hit = c["status"] == "tp1" or any((hist.get(i) or {}).get("filled", 0) > 0 for i in (g[0]["ids"]["tp"], *g[0].get("tp_extra", [])))
        if tp2_hit or (len(g) == 1 and tp1_hit and not sl_hit): return "TP2 HIT" if len(g) == 2 else "TP HIT"
        if sl_hit: return "STOPPED" + (" (after TP1)" if tp1_hit else "")
        return "CLOSED"

    def monitor(self):
        kill = (HOME / "STOP").exists() or (CD / "STOP").exists()
        for cid, c in list(self.st["calls"].items()):
            if c["status"] in TERMINAL: continue
            acc = self.ops.account(); pos = acc["position"]; orders = self.ops.open_orders()
            mine = self.ours(c, orders); tag = f"BTC {'long' if c['side'] == 1 else 'short'}"
            if kill:
                r = self.flatten(c, "STOP kill switch") if pos else {"result": "cancelled", "detail": self.cancel_ours(c)}
                c["status"] = "killed"; log("killed", id=cid, result=r); continue
            if c["status"] == "placed":
                if pos and pos["side"] == c["side"]:
                    hist = self.ops.history() or {}
                    for g in c["groups"]:
                        h = hist.get(g["ids"]["entry"]) or {}; g["filled"] = h.get("filled"); g["entry_status"] = h.get("status")
                    c.update(status="filled", fill_px=pos["entry"], fill_ts=now(), size=pos["size"],
                             risk_usd=round(pos["size"] * c["sizing"]["loss_per_unit"], 4))
                    c["risk_pct"] = round(c["risk_usd"] / c["equity_at_open"] * 100, 3)
                    log("filled", id=cid, pos=pos, planned=c["size_planned"], groups=[{k: g.get(k) for k in ("size", "filled", "entry_status")} for g in c["groups"]])
                    self.add_deferred_tps(c, pos)
                    part = f" (partial: {pos['size']} of {c['size_planned']})" if pos["size"] < c["size_planned"] - 1e-9 else ""
                    if not c["test"]:
                        tg(f"<b>FILLED</b> {tag} on Arcus @ {pos['entry']:,}\nSize {pos['size']}{part} · Stop {c['stop']:,} · "
                           f"TP1 {c['tp1']:,} · TP2 {c['tp2']:,}\nRisk {c['risk_pct']}% of Arcus equity, stop is on the exchange")
                    self.save(); continue
                if pos and pos["side"] != c["side"]:
                    r = self.cancel_ours(c, kinds={"entry"}); c["status"] = "invalidated"
                    log("ALERT_foreign_position", id=cid, pos=pos, result=r); continue
                mid = self.ops.mid()
                tagged = not c["test"] and ((c["side"] == 1 and mid >= c["tp1"]) or (c["side"] == -1 and mid <= c["tp1"]))
                if now() > c["expiry"] or self.st["halted"] or self.st["paused"] or tagged:
                    why = "expired" if now() > c["expiry"] else ("tp1_tagged_before_fill" if tagged else "guard")
                    r = self.cancel_ours(c, kinds={"entry"})
                    time.sleep(2)
                    if self.ops.account()["position"]:
                        log("cancel_raced_fill", id=cid); continue   # next loop handles it as filled
                    c["status"] = "expired" if why == "expired" else "invalidated"
                    log("entry_cancelled", id=cid, why=why, mid=mid, result=r)
                elif orders is not None and not any(o["kind"] == "entry" for o in mine) and now() - c["placed_ts"] > 60:
                    hist = self.ops.history() or {}
                    if any((hist.get(g["ids"]["entry"]) or {}).get("filled", 0) > 0 for g in c["groups"]):
                        c.update(status="closed", close_reason="filled and closed between loops", close_ts=now())
                        self.cancel_ours(c); log("ALERT_filled_and_closed_between_loops", id=cid, hist={k: hist.get(k) for g in c["groups"] for k in g["ids"].values()})
                    else:
                        c["status"] = "vanished"; log("ALERT_entry_vanished", id=cid)
                continue
            # ---- filled / tp1
            if not pos or pos["side"] != c["side"]:
                time.sleep(2)
                acc = self.ops.account(); pos = acc["position"]
                if pos and pos["side"] == c["side"]: continue
                hist = self.ops.history() or {}
                why = self._reason(c, hist)
                eq = acc["equity"]; pnl = eq - c["equity_at_open"]
                self.cancel_ours(c); c.update(status="closed", close_reason=why, pnl_usd=round(pnl, 2), close_ts=now())
                R = pnl / c["risk_usd"] if c.get("risk_usd") else 0
                log("closed", id=cid, why=why, pnl=pnl, R=R)
                if not c["test"]:
                    tg(f"<b>{why}</b> {tag} on Arcus\nPosition closed. Arcus P&amp;L since entry {pnl:+.2f} USD ({R:+.2f}R)")
                continue
            if c["status"] == "filled" and pos["size"] > c["size"] + 1e-9:          # entry still filling
                c.update(size=pos["size"], risk_usd=round(pos["size"] * c["sizing"]["loss_per_unit"], 4)); log("fill_grew", id=cid, pos=pos)
                self.add_deferred_tps(c, pos)
            # TP1 only when the TP1 order itself shows a real fill in the order history
            if c["status"] == "filled" and len(c["groups"]) == 2 and pos["size"] < c["size"] - 1e-9:
                hist = self.ops.history()
                t1 = None
                for i in (c["groups"][0]["ids"]["tp"], *c["groups"][0].get("tp_extra", [])):
                    if (hist or {}).get(i, {}).get("filled", 0) > 0: t1 = hist[i]; break
                if t1:
                    c.update(status="tp1", tp1_filled=t1["filled"], tp1_ts=now(), size=pos["size"]); log("tp1_hit", id=cid, pos=pos, tp1_order=t1)
                    if not c["test"]:
                        tg(f"<b>TP1 HIT</b> {tag} on Arcus @ {c['tp1']:,}\nClosed {t1['filled']}, runner {pos['size']} held to "
                           f"TP2 {c['tp2']:,}, stop stays {c['stop']:,} (no break-even move)")
                elif hist is not None and c.get("reduced_seen") != pos["size"]:
                    c["reduced_seen"] = pos["size"]; log("ALERT_position_reduced_not_tp1", id=cid, pos=pos, recorded=c["size"])
            # exchange stop must cover the position (grace 30 s after the fill)
            if orders is not None and now() - c.get("fill_ts", 0) > 30:
                stops = [o for o in orders if o["kind"] == "stop"]
                if not stops:
                    sw = CFG["stop_worst_pct"] / 100; M = self.M
                    worst = M.px(c["stop"] * (1 - sw), "down") if c["side"] == 1 else M.px(c["stop"] * (1 + sw), "up")
                    r = self.ops.position_stop(pos, c["stop"], worst)
                    log("ALERT_stop_missing_replaced", id=cid, result=r)
                    if not r.get("ok"):
                        log("ALERT_stop_failed_flattening", id=cid, result=self.flatten(c, "stop could not be placed"))
                        if not c["test"]: tg(f"<b>CLOSED</b> {tag} on Arcus: exchange stop could not be placed, position flattened")
        self.save()

    def add_deferred_tps(self, c, pos):
        """Add TPs Arcus rejected at placement (wrong side of the oracle then) now that the position exists."""
        for g in c["groups"]:
            if not g.get("tp_deferred"): continue
            sz = self.M.floor_size(min(g["size"], pos["size"]))
            r = self.ops.place_partial(c["side"], sz, tp=g["tp"], tag=g["tag"] + "d")
            log("deferred_tp", id=c["id"], tag=g["tag"], size=sz, tp=g["tp"], result=r)
            if r.get("ok"):
                g["tp_deferred"] = False; g.setdefault("tp_extra", []).append(r["ids"]["tp"])
                c.setdefault("extra_ids", []).append(r["ids"]["tp"])

    def run(self):
        log("start", equity=self.equity(fresh=True), cfg={k: CFG[k] for k in ("risk", "combined_cap", "eff_lev_cap", "margin_floor_usd")},
            active=[k for k, c in self.st["calls"].items() if c["status"] not in TERMINAL])
        while True:
            try:
                self.guards(); self.inbox(); self.monitor()
                (CD / "heartbeat").write_text(iso())
            except Exception as e:
                log("loop_error", error=_redact(f"{type(e).__name__}: {e}")[:300], tb=_redact(traceback.format_exc()[-600:]))
                time.sleep(15)
            time.sleep(CFG["poll_s"])


def main():
    import exchange_arcus as XA
    live = os.environ.get("ARCUS_CALLS_LIVE") == "1"
    ops = ArcusOps(XA.ArcusExchange(allow_send=live, market="BTC-USD"))
    ops.keycheck()
    if not live:
        log("practice_mode", note="ARCUS_CALLS_LIVE!=1: nothing is sent to Arcus (orders rejected locally)")
    Exec(ops).run()


if __name__ == "__main__":
    main()
