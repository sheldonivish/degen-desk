"""Build and cache all engine outputs per symbol."""
import pickle, time, sys
from pathlib import Path
import numpy as np
import engine as E

CACHE = Path(__file__).resolve().parent / "cache"; CACHE.mkdir(exist_ok=True)
TFS = (1, 3, 5, 15, 60, 240)

def build(symbol):
    t0 = time.time()
    d1 = E.load_1m(symbol)
    out = dict(symbol=symbol)
    for m in TFS:
        tf = E.resample(d1, m)
        st = E.structure(tf)
        out[m] = dict(tf=tf, st=st, atr=E.atr(tf))
        print(symbol, m, "structure", len(st["ev_i"]), f"{time.time()-t0:.1f}s", flush=True)
    for m in (1, 5, 15, 60):
        out[m]["ob"] = E.order_blocks(out[m]["tf"])
        out[m]["fvg"] = E.fvgs(out[m]["tf"])
        print(symbol, m, "obs", len(out[m]["ob"]["side"]), f"{time.time()-t0:.1f}s", flush=True)
    for m in (1, 5, 15):
        out[m]["piv"] = E.pivots(out[m]["tf"], 2)
    for m in (5, 15):
        out[m]["rng"] = E.ranges(out[m]["tf"], out[m]["st"])
    print(symbol, "ranges", len(out[15]["rng"]["ev"]), f"{time.time()-t0:.1f}s", flush=True)
    with open(CACHE / f"{symbol}.pkl", "wb") as f:
        pickle.dump(out, f, protocol=5)

if __name__ == "__main__":
    for s in sys.argv[1:]:
        build(s)
