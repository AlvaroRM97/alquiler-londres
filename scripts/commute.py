#!/usr/bin/env python3
"""Calcula, con la API pública de TfL, el trayecto de cada piso a la oficina (a pie, bici y transporte)."""
import datetime as dt, json, math, os, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OFFICE = (51.5082, -0.1235)  # 1 Embankment Place, WC2N 6RH (aproximado)
BUDGET_SECONDS = int(os.environ.get("COMMUTE_BUDGET", "1200"))
PAUSE = 1.3
LOG = []


def load(p, d):
    p = os.path.join(ROOT, p)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d


def save(p, data):
    with open(os.path.join(ROOT, p), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def km(a, b):
    r = math.pi / 180
    x = math.sin((a[0] - b[0]) * r / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((a[1] - b[1]) * r / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(x))


def next_weekday():
    d = dt.date.today() + dt.timedelta(days=1)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d.strftime("%Y%m%d")


def call(frm, mode=None):
    q = {"date": next_weekday(), "time": "0830", "timeIs": "Arriving", "journeyPreference": "LeastTime"}
    if mode:
        q["mode"] = mode
    url = ("https://api.tfl.gov.uk/Journey/JourneyResults/%.5f,%.5f/to/%.5f,%.5f?" % (frm[0], frm[1], OFFICE[0], OFFICE[1])
           + urllib.parse.urlencode(q))
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "alquiler-londres/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            LOG.append("HTTP %s %s" % (e.code, url[:140]))
            if e.code == 429:
                time.sleep(30)
            elif e.code in (300, 404):
                return None
            else:
                time.sleep(3)
        except Exception as e:  # noqa
            LOG.append("ERR %s" % e)
            time.sleep(3)
    raise RuntimeError("TfL no responde")


def parse(resp, transit):
    js = (resp or {}).get("journeys") or []
    if not js:
        return None
    j = min(js, key=lambda x: x.get("duration", 9999))
    out = {"min": int(j.get("duration", 0))}
    if transit:
        names, walk, rides = [], 0, 0
        for lg in j.get("legs", []):
            mode = (lg.get("mode") or {}).get("id", "")
            if mode in ("walking", "cycle"):
                walk += int(lg.get("duration", 0))
                continue
            rides += 1
            ro = (lg.get("routeOptions") or [{}])[0].get("name") or (lg.get("mode") or {}).get("name") or mode
            if mode == "bus":
                ro = "bus " + ro
            names.append(ro)
        out.update(changes=max(rides - 1, 0), walk=walk, lines=names)
    return out


def main():
    listings = load("data/listings.json", {})
    com = load("data/commute.json", {})
    todo = [d for d in listings.values() if d.get("state") == "active" and d.get("lat") is not None and d["id"] not in com]
    todo.sort(key=lambda d: km((d["lat"], d["lng"]), OFFICE))
    t0, done, fails = time.time(), 0, 0
    for d in todo:
        if time.time() - t0 > BUDGET_SECONDS:
            break
        p = (d["lat"], d["lng"])
        try:
            r = {"transit": parse(call(p), True)}
            time.sleep(PAUSE)
            r["walk"] = parse(call(p, "walking"), False)
            time.sleep(PAUSE)
            r["bike"] = parse(call(p, "cycle"), False)
            time.sleep(PAUSE)
        except RuntimeError:
            fails += 1
            if fails >= 3:
                break
            continue
        fails = 0
        r["at"] = dt.date.today().isoformat()
        com[d["id"]] = r
        done += 1
        if done % 20 == 0:
            save("data/commute.json", com)
    save("data/commute.json", com)
    # limpiar los de anuncios que ya no existen
    left = len([1 for d in listings.values() if d.get("state") == "active" and d.get("lat") is not None and d["id"] not in com])
    print("calculados=%d pendientes=%d" % (done, left))
    open(os.path.join(ROOT, "data", "_commute_log.txt"), "w").write("\n".join(LOG[-30:]) + "\n")


if __name__ == "__main__":
    main()
