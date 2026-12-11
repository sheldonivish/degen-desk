"""In-sample grid per setup / TF stack. OOS numbers are stored but NOT used for selection."""
import pickle, sys, itertools, json, time
import numpy as np, pandas as pd
from datetime import datetime, timezone
import engine as E, setups as S, sim as Z

def idx(ts, y, m, d):
    return int(np.searchsorted(ts, int(datetime(y, m, d, tzinfo=timezone.utc).timestamp() * 1000)))

GRIDS = {
    "A": dict(mode=["aligned", "aggressive"], msf_only=[True, False], need_htf_pull=[False, True], minrr1=[0.5, 1.0, 2.0]),
    "RIMC": dict(msf_only=[True, False], win=[48, 96]),
    "B": dict(range_only=[False, True], win=[4, 8, 16], minrr=[1.5, 2.0]),
    "G": dict(need_reason=[True, False], need_ffb=[False, True], ctx=["htf_or_disc", "htf", "none"]),
    "C": dict(react=[4, 8], win=[16, 32], minrr=[2.0, 3.0]),
    "D": dict(max_out=[1, 3], va_only=[False, True], gate=[True, False]),
    "F": dict(max_out=[1, 3], gate=[True, False]),
    "PO3": dict(min_out=[2, 4], win=[16, 32]),
    "E": dict(win=[48, 96]),
}
MGMT = ["fixed", "tp1", "partial", "cap2", "cap3", "cap5", "pc2"]
FILTERS = {"none": {"cap_counter": False}, "cap": {"cap_counter": True}, "pd": {"pd": True},
           "pd_ret_ovh": {"pd": True, "ret": True, "overhead": True}, "ret_ovh": {"ret": True, "overhead": True}}
YEARS = [(2022, 2, 1, 2023, 1, 1), (2023, 1, 1, 2024, 1, 1), (2024, 1, 1, 2025, 1, 1), (2025, 1, 1, 2026, 1, 1), (2026, 1, 1, 2026, 6, 19)]

def main(sym, stack, models=None, slip=2.0):
    cache = pickle.load(open(f"cache/{sym}.pkl", "rb"))
    d1 = E.load_1m(sym); ts = d1["ts"]
    ctx = S.Ctx(cache, d1, *stack)
    IS0, OOS0, END = idx(ts, 2022, 2, 1), idx(ts, 2026, 6, 19), len(ts)
    yr = [(idx(ts, a, b, c), idx(ts, d, e, f)) for a, b, c, d, e, f in YEARS]
    rows = []
    for name in (models or GRIDS):
        g = GRIDS[name]; keys = list(g)
        t0 = time.time()
        for vals in itertools.product(*[g[k] for k in keys]):
            p = dict(zip(keys, vals))
            raw = S.MODELS[name](ctx, p)
            for fname, f in FILTERS.items():
                sig = S.apply_filters(ctx, raw, f)
                for mg in MGMT:
                    tr = Z.resolve_all(sig, ctx, mg, slip_bps=slip)
                    row = dict(sym=sym, stack="/".join(map(str, stack)), model=name, params=json.dumps(p), filt=fname, mgmt=mg, nsig=len(sig))
                    for lab, a, b in (("is", IS0, OOS0), ("oos", OOS0, END)):
                        m = Z.metrics(Z.portfolio(tr, ts, a, b, 0.01), ts, a, b)
                        for k in ("trades", "win", "avgR", "pf", "sharpe", "maxdd", "ret"):
                            row[f"{lab}_{k}"] = m[k]
                    pos = 0
                    for (a, b) in yr:
                        m = Z.metrics(Z.portfolio(tr, ts, a, b, 0.01), ts, a, b)
                        pos += m["ret"] > 0
                    row["is_pos_years"] = pos
                    rows.append(row)
        print(sym, stack, name, f"{time.time()-t0:.0f}s", flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(f"results/grid_{sym}_{'-'.join(map(str, stack))}.csv", index=False)

if __name__ == "__main__":
    import os; os.makedirs("results", exist_ok=True)
    sym = sys.argv[1]; stack = [int(x) for x in sys.argv[2].split(",")]
    models = sys.argv[3].split(",") if len(sys.argv) > 3 else None
    main(sym, stack, models)
