"""Final honest evaluation of the selected configs (picked on BTC in-sample only)."""
import pickle, json, gc
import numpy as np, pandas as pd
from datetime import datetime, timezone
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import engine as E, setups as S, sim as Z
from grid import FILTERS, MGMT

def idx(ts, y, m, d):
    return int(np.searchsorted(ts, int(datetime(y, m, d, tzinfo=timezone.utc).timestamp() * 1000)))

sel = pd.read_csv("results/selected_btc.csv")
ROBUST = ["A", "G", "RIMC"]
COSTS = {"base_2bps": (2.0, 0.0, 0.0), "stress_4bps": (4.0, 0.0, 0.0), "premium_fee_2bps": (2.0, 2.8, 0.4)}
YEARS = [2022, 2023, 2024, 2025, 2026]

trades = {}   # (sym, model, cost, mgmt) -> list
mgmt_tab = []
for sym in ("BTCUSDT", "ETHUSDT"):
    cache = pickle.load(open(f"cache/{sym}.pkl", "rb"))
    d1 = E.load_1m(sym); ts = d1["ts"]
    for _, r in sel.iterrows():
        stack = [int(x) for x in r["stack"].split("/")]
        ctx = S.Ctx(cache, d1, *stack)
        raw = S.MODELS[r.model](ctx, json.loads(r.params))
        sig = S.apply_filters(ctx, raw, FILTERS[r.filt])
        for cname, (slip, ft, fm) in COSTS.items():
            trades[(sym, r.model, cname, r.mgmt)] = [dict(t, sym=sym) for t in Z.resolve_all(sig, ctx, r.mgmt, slip, ft, fm)]
        if r.model in ROBUST:
            for mg in MGMT:
                if mg != r.mgmt:
                    trades[(sym, r.model, "base_2bps", mg)] = [dict(t, sym=sym) for t in Z.resolve_all(sig, ctx, mg, 2.0)]
    TS = ts
    del cache; gc.collect()

ts = TS
IS0, OOS0, END = idx(ts, 2022, 2, 1), idx(ts, 2026, 6, 19), len(ts)
WIN = {"IS 2022-02-01..2026-06-18": (IS0, OOS0), "OOS 2026-06-19..2026-10-07": (OOS0, END)}

def portfolio_multi(tr, a, b, risk, lev_cap=10.0, day_cap_r=4.0):
    tr = sorted([x for x in tr if a <= x["t_in"] < b], key=lambda x: (x["t_in"], x["t_sig"]))
    busy = {}; eq = 1.0; out = []; day_r = {}
    for x in tr:
        if x["t_in"] <= busy.get(x["sym"], -1):
            continue
        day = ts[x["t_in"]] // 86_400_000
        if day_r.get(day, 0.0) <= -day_cap_r:
            continue
        scale = min(1.0, lev_cap * x["stop_pct"] / risk)
        ret = risk * scale * x["R"]
        eq *= 1 + ret
        y = dict(x); y["ret"] = ret; y["eq"] = eq; out.append(y)
        busy[x["sym"]] = x["t_out"]
        dx = ts[x["t_out"]] // 86_400_000
        day_r[dx] = day_r.get(dx, 0.0) + x["R"] * scale
    return out

def row(label, tr, a, b, risk):
    m = Z.metrics(portfolio_multi(tr, a, b, risk), ts, a, b)
    return dict(book=label, risk=f"{risk:.0%}", trades=m["trades"], win=round(m["win"], 3), avgR=round(m["avgR"], 3),
                pf=round(m["pf"], 2), sharpe=round(m["sharpe"], 2), maxdd=f"{m['maxdd']:.1%}", ret=f"{m['ret']:.1%}",
                cagr=f"{m['cagr']:.1%}", streak=m["streak"], tstat=round(m["tstat"], 2))

res = []
for _, r in sel.iterrows():
    for sym in ("BTCUSDT", "ETHUSDT"):
        for cname in COSTS:
            tr = trades[(sym, r.model, cname, r.mgmt)]
            for wl, (a, b) in WIN.items():
                for risk in (0.01, 0.02):
                    x = row(f"{r.model} {sym[:3]}", tr, a, b, risk); x.update(window=wl, cost=cname, robust=r.model in ROBUST); res.append(x)
per_setup = pd.DataFrame(res)
per_setup.to_csv("results/per_setup.csv", index=False)

# management comparison (BTC + ETH, robust setups, base costs, 1% risk)
mrows = []
for mdl in ROBUST:
    r = sel[sel.model == mdl].iloc[0]
    for mg in MGMT:
        for sym in ("BTCUSDT", "ETHUSDT"):
            tr = trades[(sym, mdl, "base_2bps", mg)] if (sym, mdl, "base_2bps", mg) in trades else None
            if tr is None:
                continue
            for wl, (a, b) in WIN.items():
                x = row(f"{mdl} {sym[:3]}", tr, a, b, 0.01); x.update(mgmt=mg, window=wl, chosen=(mg == r.mgmt)); mrows.append(x)
mg_df = pd.DataFrame(mrows); mg_df.to_csv("results/management_compare.csv", index=False)

# combined portfolios
books = {}
for cname in COSTS:
    b_btc = []; b_all = []
    for mdl in ROBUST:
        r = sel[sel.model == mdl].iloc[0]
        b_btc += trades[("BTCUSDT", mdl, cname, r.mgmt)]
        b_all += trades[("BTCUSDT", mdl, cname, r.mgmt)] + trades[("ETHUSDT", mdl, cname, r.mgmt)]
    books[("BTC A+G+RIMC", cname)] = b_btc
    books[("BTC+ETH A+G+RIMC", cname)] = b_all
crow = []
for (bn, cname), tr in books.items():
    for wl, (a, b) in WIN.items():
        for risk in (0.01, 0.02):
            x = row(bn, tr, a, b, risk); x.update(window=wl, cost=cname); crow.append(x)
    # yearly
for (bn, cname), tr in books.items():
    if cname != "base_2bps":
        continue
    for y in YEARS:
        a = idx(ts, y, 1, 1) if y > 2022 else IS0
        b = idx(ts, y + 1, 1, 1) if y < 2026 else END
        b = min(b, END)
        x = row(bn, tr, a, b, 0.01); x.update(window=f"year {y}" + (" (incl. OOS)" if y == 2026 else ""), cost=cname); crow.append(x)
comb = pd.DataFrame(crow); comb.to_csv("results/combined.csv", index=False)

# OOS trade list + equity charts
oos = portfolio_multi(books[("BTC+ETH A+G+RIMC", "base_2bps")], OOS0, END, 0.01)
pd.DataFrame([{k: v for k, v in t.items()} | {"entry_time_utc": datetime.fromtimestamp(ts[t["t_in"]] / 1000, timezone.utc).isoformat(),
               "exit_time_utc": datetime.fromtimestamp(ts[t["t_out"]] / 1000, timezone.utc).isoformat()} for t in oos]).to_csv("results/oos_trades_combined.csv", index=False)

def curve(tr, a, b, risk):
    tk = portfolio_multi(tr, a, b, risk)
    x = [datetime.fromtimestamp(ts[a] / 1000, timezone.utc)] + [datetime.fromtimestamp(ts[t["t_out"]] / 1000, timezone.utc) for t in tk]
    y = [1.0] + [t["eq"] for t in tk]
    return x, y

fig, axes = plt.subplots(2, 1, figsize=(12, 9))
for risk, col in ((0.01, "#0f6e56"), (0.02, "#b45309")):
    for bn, ls in (("BTC+ETH A+G+RIMC", "-"), ("BTC A+G+RIMC", ":")):
        x, y = curve(books[(bn, "base_2bps")], IS0, END, risk)
        axes[0].plot(x, y, ls, color=col, label=f"{bn} @ {risk:.0%} risk")
        x, y = curve(books[(bn, "base_2bps")], OOS0, END, risk)
        axes[1].plot(x, y, ls, color=col, label=f"{bn} @ {risk:.0%} risk")
    x, y = curve(books[("BTC+ETH A+G+RIMC", "stress_4bps")], OOS0, END, risk)
    axes[1].plot(x, y, "--", color=col, alpha=0.5, label=f"BTC+ETH @ {risk:.0%}, 4 bps stress")
axes[0].axvline(datetime(2026, 6, 19, tzinfo=timezone.utc), color="k", lw=1)
axes[0].text(datetime(2026, 6, 25, tzinfo=timezone.utc), axes[0].get_ylim()[0], " OOS", va="bottom")
axes[0].set_yscale("log"); axes[0].set_title("Course strategy (Models A + G + RIMC), full history Feb 2022 - Oct 2026, 2 bps/side, 0 fee (Lighter Standard)")
axes[1].set_title("Out-of-sample only: 19 Jun - 7 Oct 2026 (never used for selection)")
for ax in axes:
    ax.grid(alpha=0.3); ax.legend(fontsize=8); ax.set_ylabel("equity (start = 1.0)")
plt.tight_layout(); plt.savefig("results/equity_combined.png", dpi=120)

# per-setup OOS chart
fig, ax = plt.subplots(figsize=(12, 5))
for mdl, col in zip(ROBUST, ("#0f6e56", "#1d4ed8", "#b45309")):
    r = sel[sel.model == mdl].iloc[0]
    for sym, ls in (("BTCUSDT", "-"), ("ETHUSDT", ":")):
        x, y = curve(trades[(sym, mdl, "base_2bps", r.mgmt)], IS0, END, 0.01)
        ax.plot(x, y, ls, color=col, label=f"{mdl} {sym[:3]} 1%")
ax.axvline(datetime(2026, 6, 19, tzinfo=timezone.utc), color="k", lw=1)
ax.set_yscale("log"); ax.grid(alpha=0.3); ax.legend(fontsize=8); ax.set_title("Per-setup equity, 1% risk, base costs (BTC solid, ETH dotted); OOS right of the line")
plt.tight_layout(); plt.savefig("results/equity_per_setup.png", dpi=120)
print("done")
