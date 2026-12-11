import pandas as pd, json
def md(df):
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    return "\n".join(out)
W = {"IS 2022-02-01..2026-06-18": "IS", "OOS 2026-06-19..2026-10-07": "OOS"}
p = pd.read_csv("results/per_setup.csv"); p["w"] = p.window.map(W)
sel = pd.read_csv("results/selected_btc.csv")
rows = []
for _, s in sel.iterrows():
    for sym in ("BTC", "ETH"):
        for w in ("IS", "OOS"):
            a = p[(p.book == f"{s.model} {sym}") & (p.w == w) & (p.cost == "base_2bps")]
            r1 = a[a.risk == "1%"].iloc[0]; r2 = a[a.risk == "2%"].iloc[0]
            s4 = p[(p.book == f"{s.model} {sym}") & (p.w == w) & (p.cost == "stress_4bps") & (p.risk == "1%")].iloc[0]
            rows.append({"setup": s.model, "sym": sym, "window": w, "trades": r1.trades, "win": f"{r1.win:.0%}", "avg R": f"{r1.avgR:+.2f}",
                         "PF": r1.pf, "Sharpe": r1.sharpe, "maxDD 1%": r1.maxdd, "return 1%": r1.ret, "maxDD 2%": r2.maxdd, "return 2%": r2.ret,
                         "avg R @4bps": f"{s4.avgR:+.2f}"})
T1 = md(pd.DataFrame(rows))
c = pd.read_csv("results/combined.csv"); c["w"] = c.window.map(W)
rows = []
for book in ("BTC A+G+RIMC", "BTC+ETH A+G+RIMC"):
    for cost in ("base_2bps", "stress_4bps", "premium_fee_2bps"):
        for w in ("IS", "OOS"):
            a = c[(c.book == book) & (c.cost == cost) & (c.w == w)]
            r1 = a[a.risk == "1%"].iloc[0]; r2 = a[a.risk == "2%"].iloc[0]
            rows.append({"book": book, "costs": cost, "window": w, "trades": r1.trades, "win": f"{r1.win:.0%}", "avg R": f"{r1.avgR:+.2f}",
                         "PF": r1.pf, "Sharpe 1%": r1.sharpe, "maxDD 1%": r1.maxdd, "return 1%": r1.ret, "CAGR 1%": r1.cagr,
                         "Sharpe 2%": r2.sharpe, "maxDD 2%": r2.maxdd, "return 2%": r2.ret, "CAGR 2%": r2.cagr, "worst losing streak": r1.streak})
T2 = md(pd.DataFrame(rows))
y = c[c.window.str.startswith("year")][["book", "window", "trades", "win", "avgR", "pf", "sharpe", "maxdd", "ret"]]
T3 = md(y)
m = pd.read_csv("results/management_compare.csv"); m["w"] = m.window.map(W)
m = m[m.book.str.endswith("BTC")]
rows = []
for (bk, mg), g in m.groupby(["book", "mgmt"], sort=False):
    i = g[g.w == "IS"].iloc[0]; o = g[g.w == "OOS"].iloc[0]
    rows.append({"setup": bk, "management": mg + (" (chosen)" if i.chosen else ""), "IS trades": i.trades, "IS avg R": f"{i.avgR:+.2f}", "IS PF": i.pf,
                 "IS maxDD 1%": i.maxdd, "OOS trades": o.trades, "OOS avg R": f"{o.avgR:+.2f}", "OOS PF": o.pf})
T4 = md(pd.DataFrame(rows))
sel2 = sel.copy()
sel2["params"] = sel2.params.apply(lambda s: ", ".join(f"{k}={v}" for k, v in json.loads(s).items()))
T5 = md(sel2[["model", "stack", "params", "filt", "mgmt", "is_n", "is_avgR", "is_pf", "is_sh", "nb_n", "nb_is_pf_gt1", "nb_oos_pf_gt1", "nb_med_oos_avgR"]])
open("results/tables.json", "w").write(json.dumps(dict(T1=T1, T2=T2, T3=T3, T4=T4, T5=T5)))
print(T2); print(); print(T5)
