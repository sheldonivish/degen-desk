import pandas as pd, glob
pd.set_option("display.width",280); pd.set_option("display.max_columns",40); pd.set_option("display.max_colwidth",75)
b = pd.concat([pd.read_csv(f) for f in glob.glob("results/grid_BTCUSDT_*.csv")])
e = pd.concat([pd.read_csv(f) for f in glob.glob("results/grid_ETHUSDT_*.csv")])
k = ["stack", "model", "params", "filt", "mgmt"]
j = b.merge(e, on=k, suffixes=("_b", "_e"))
j["min_is_sh"] = j[["is_sharpe_b", "is_sharpe_e"]].min(axis=1)
ok = j[(j.is_trades_b >= 50) & (j.is_trades_e >= 50) & (j.is_pf_b > 1) & (j.is_pf_e > 1)]
print("configs tested on both:", len(j), " positive IS on both:", len(ok), f"({len(ok)/len(j):.1%})")
print("of those, OOS PF>1 on both:", ((ok.oos_pf_b > 1) & (ok.oos_pf_e > 1)).mean().round(3),
      " OOS PF>1 on BTC:", (ok.oos_pf_b > 1).mean().round(3), " ETH:", (ok.oos_pf_e > 1).mean().round(3))
print("baseline (all configs) OOS PF>1 BTC:", (j.oos_pf_b > 1).mean().round(3), " ETH:", (j.oos_pf_e > 1).mean().round(3))
top = ok.sort_values("min_is_sh", ascending=False).groupby("model").head(2)
cols = k + ["is_trades_b", "is_avgR_b", "is_pf_b", "is_sharpe_b", "is_trades_e", "is_avgR_e", "is_pf_e", "is_sharpe_e",
            "oos_trades_b", "oos_avgR_b", "oos_pf_b", "oos_trades_e", "oos_avgR_e", "oos_pf_e"]
print(top[cols].round(3).to_string(index=False))
top.to_csv("results/selected_pooled.csv", index=False)
