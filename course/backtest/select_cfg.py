import pandas as pd, glob, json, numpy as np
pd.set_option("display.width",260); pd.set_option("display.max_columns",40); pd.set_option("display.max_colwidth",80)
d = pd.concat([pd.read_csv(f) for f in glob.glob("results/grid_BTCUSDT_*.csv")], ignore_index=True)
e = d[(d.is_trades >= 60) & (d.is_pos_years >= 3) & (d.is_pf > 1)]
rows = []
for (m), g in e.groupby("model"):
    best = g.sort_values("is_sharpe", ascending=False).iloc[0]
    P = json.loads(best.params)
    same = d[(d.model == m) & (d["stack"] == best["stack"])]
    nb = []
    for _, r in same.iterrows():
        q = json.loads(r.params)
        diff = sum(q[k] != P[k] for k in P) + (r.filt != best.filt) + (r.mgmt != best.mgmt)
        if diff == 1:
            nb.append(r)
    nb = pd.DataFrame(nb)
    rows.append(dict(model=m, stack=best["stack"], params=best.params, filt=best.filt, mgmt=best.mgmt,
                     is_n=best.is_trades, is_avgR=round(best.is_avgR, 3), is_pf=round(best.is_pf, 2), is_sh=round(best.is_sharpe, 2),
                     is_dd=round(best.is_maxdd, 3), oos_n=best.oos_trades, oos_avgR=round(best.oos_avgR, 3), oos_pf=round(best.oos_pf, 2),
                     oos_sh=round(best.oos_sharpe, 2), nb_n=len(nb), nb_is_pf_gt1=round((nb.is_pf > 1).mean(), 2) if len(nb) else np.nan,
                     nb_med_is_sh=round(nb.is_sharpe.median(), 2) if len(nb) else np.nan,
                     nb_oos_pf_gt1=round((nb.oos_pf > 1).mean(), 2) if len(nb) else np.nan,
                     nb_med_oos_avgR=round(nb.oos_avgR.median(), 3) if len(nb) else np.nan))
s = pd.DataFrame(rows).sort_values("is_sh", ascending=False)
print(s.to_string(index=False))
s.to_csv("results/selected_btc.csv", index=False)
