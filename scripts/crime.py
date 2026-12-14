#!/usr/bin/env python3
"""Delitos registrados cerca de cada zona/piso, con la API abierta de la policía (data.police.uk)."""
import collections, datetime as dt, json, os, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "alquiler-londres/1.0"
NMONTHS = 3


def load(p, d):
    p = os.path.join(ROOT, p)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d


def save(p, data):
    with open(os.path.join(ROOT, p), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def get(url, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (404, 503):
                return None
            time.sleep(2 * (i + 1))
        except Exception as e:  # noqa
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(str(last))


def months_back(ym, n):
    y, m = int(ym[:4]), int(ym[5:7])
    out = []
    for _ in range(n):
        out.append("%04d-%02d" % (y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def cell_key(d):
    return "%.2f,%.2f" % (round(d["lat"], 2), round(d["lng"], 2))


def main():
    ls = load("data/listings.json", {})
    act = [d for d in ls.values() if d.get("state") == "active" and d.get("lat") is not None]
    last = (get("https://data.police.uk/api/crime-last-updated") or {}).get("date", "")[:7]
    if not last:
        print("sin fecha de última actualización de la policía", file=sys.stderr)
        sys.exit(0)
    months = months_back(last, NMONTHS)
    cr = load("data/crime.json", {"months": [], "cells": {}})
    if cr.get("months") != months:
        cr = {"months": months, "cells": {}}
    cells = collections.defaultdict(list)
    for d in act:
        cells[cell_key(d)].append(d)
    done = 0
    for key in sorted(cells):
        if key in cr["cells"]:
            continue
        lat, lng = key.split(",")
        tot, cats, okm = 0, collections.Counter(), 0
        for m in months:
            data = get("https://data.police.uk/api/crimes-street/all-crime?lat=%s&lng=%s&date=%s" % (lat, lng, m))
            time.sleep(0.12)
            if data is None:
                continue
            okm += 1
            tot += len(data)
            for c in data:
                cats[c.get("category", "other-crime")] += 1
        if okm == 0:
            continue
        cr["cells"][key] = {"per_month": round(tot / okm), "cats": {k: round(v / okm, 1) for k, v in cats.most_common()}, "months_ok": okm}
        done += 1
        if done % 20 == 0:
            save("data/crime.json", cr)
    # resumen por zona (ponderado por número de pisos)
    zones = collections.defaultdict(lambda: {"n": 0, "tot": 0.0, "cats": collections.Counter()})
    for key, ds in cells.items():
        c = cr["cells"].get(key)
        if not c:
            continue
        for d in ds:
            z = zones[d["zone"]]
            z["n"] += 1
            z["tot"] += c["per_month"]
            for k, v in c["cats"].items():
                z["cats"][k] += v
    cr["zones"] = {k: {"n": v["n"], "per_month": round(v["tot"] / v["n"]), "cats": {c: round(x / v["n"], 1) for c, x in v["cats"].most_common()}} for k, v in zones.items() if v["n"]}
    cr["map"] = {d["id"]: cell_key(d) for d in act}
    cr["updated"] = dt.date.today().isoformat()
    save("data/crime.json", cr)
    print("celdas=%d nuevas=%d meses=%s" % (len(cr["cells"]), done, ",".join(months)))


if __name__ == "__main__":
    main()
