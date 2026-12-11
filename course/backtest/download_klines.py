#!/usr/bin/env python3
"""Binance USD-M public 1m klines 2022-01 .. 2026-10-08 (no keys). Saves parquet-like npz per symbol."""
import io, zipfile, urllib.request, sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np

OUT = Path(__file__).resolve().parent / "data"; OUT.mkdir(parents=True, exist_ok=True)

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "research"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()

def jobs(symbol):
    y, m = 2022, 1
    while (y, m) <= (2026, 9):
        mo = f"{y:04d}-{m:02d}"
        yield mo, f"https://data.binance.vision/data/futures/um/monthly/klines/{symbol}/1m/{symbol}-1m-{mo}.zip"
        m += 1
        if m == 13: m, y = 1, y + 1
    d = datetime(2026, 10, 1, tzinfo=timezone.utc)
    while d < datetime(2026, 10, 9, tzinfo=timezone.utc):
        s = d.strftime("%Y-%m-%d")
        yield s, f"https://data.binance.vision/data/futures/um/daily/klines/{symbol}/1m/{symbol}-1m-{s}.zip"
        d += timedelta(days=1)

def fetch(url):
    for k in range(4):
        try:
            raw = get(url)
            z = zipfile.ZipFile(io.BytesIO(raw))
            return z.read(z.namelist()[0]).decode(), None
        except Exception as e:
            err = str(e)
    return None, err

def parse(text):
    rows = []
    for line in text.splitlines():
        if not line or line[0] not in "0123456789": continue
        p = line.split(",")
        rows.append((int(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[5]), float(p[9])))
    return rows

def download(symbol):
    bag = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch, u): n for n, u in jobs(symbol)}
        for f in as_completed(futs):
            n = futs[f]; t, e = f.result()
            if t is None: print("MISS", symbol, n, e, flush=True); continue
            bag[n] = parse(t)
    rows = {}
    for n in sorted(bag):
        for r in bag[n]: rows[r[0]] = r
    arr = np.array([rows[k] for k in sorted(rows)], dtype=np.float64)
    np.save(OUT / f"{symbol}_1m.npy", arr)
    print("WROTE", symbol, arr.shape, datetime.fromtimestamp(arr[0,0]/1000, timezone.utc), datetime.fromtimestamp(arr[-1,0]/1000, timezone.utc), flush=True)

if __name__ == "__main__":
    for s in sys.argv[1:] or ["BTCUSDT", "ETHUSDT"]:
        download(s)
