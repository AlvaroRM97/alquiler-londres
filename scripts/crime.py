#!/usr/bin/env python3
"""Delitos registrados cerca de cada zona/piso, con la API abierta de la policía (data.police.uk)."""
import collections, csv, datetime as dt, io, json, math, os, sys, time, urllib.request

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


WEIGHTS = {"violent-crime": 1.0, "robbery": 1.5, "theft-from-the-person": 1.0, "burglary": 1.0, "possession-of-weapons": 1.0,
           "anti-social-behaviour": 0.5, "drugs": 0.5, "public-order": 0.5, "criminal-damage-arson": 0.3}
PLACES = [("comercio", ("shopping area", "supermarket", "petrol station", "retail")), ("ocio nocturno", ("nightclub", "pub/bar", "pub,", "bar/", "night")),
          ("ocio y cultura", ("theatre", "concert", "cinema", "sports", "stadium")), ("transporte", ("station", "bus/coach", "railway", "underground")),
          ("hospital", ("hospital",)), ("parque", ("park/", "open space", "parks")), ("aparcamiento", ("parking area",))]
ZONE_NOTES = {
 "canada-water": "Centro comercial Canada Water, cine y ocio: los delitos de tiendas y de gente de paso inflan las cifras; Rotherhithe residencial es más tranquilo.",
 "canary-wharf": "Distrito de oficinas con muchísima población trabajadora de día y pocos residentes: la tasa por habitante sale peor de lo que se vive en la calle (la zona es muy vigilada).",
 "battersea": "Battersea Power Station (centro comercial y ocio), Clapham Junction y Battersea Park concentran robos y antisocial; el entorno residencial es más tranquilo.",
 "hammersmith": "Centro comercial King's Mall, estación y teatros (Apollo): muchos hurtos en tiendas y gente de paso; varias zonas de pubs.",
 "primrose-hill": "Regent's Park y Primrose Hill son tranquilos, pero a 1 milla entra Camden (ocio nocturno y mercados) y Euston, que suben las cifras.",
 "dalston-hackney": "Dalston tiene mucha vida nocturna (bares y clubes) y estaciones: más robos a personas, antisocial y drogas, sobre todo de noche y fines de semana.",
 "vauxhall": "Vauxhall (estación, intercambiador, discotecas y bares junto al puente) y Nine Elms (edificios nuevos, Battersea Power Station): la vida nocturna y el flujo de gente de paso suben los delitos.",
 "kennington": "Zona residencial tranquila, con Oval y el estadio de cricket cerca; Elephant & Castle y Vauxhall, a 1 milla, aportan centro comercial, tráfico y ocio.",
 "bermondsey": "Bermondsey Street y la Beer Mile tienen ambiente de fin de semana; más al este es muy residencial. London Bridge, a 1 milla, aporta mucha gente de paso.",
 "borough": "Borough Market, bares, el Shard y London Bridge (estación enorme): turismo y ocio nocturno, con hurtos de móviles y carteras que inflan las cifras.",
 "clapham-common": "Clapham High Street y la estación concentran bares, pubs y ocio nocturno, y el parque atrae a mucha gente en verano: suben antisocial y hurtos; las calles residenciales del Old Town son más tranquilas.",
 "clapham-north": "Zona más urbana, con ocio nocturno junto a la estación, Clapham High Street y Stockwell/Brixton a 1 milla, que aportan delitos de gente de paso.",
 "maida-vale": "Residencial y de calidad (canales, casas); Edgware Road y Paddington al sur, y Kilburn al norte, aportan delitos de comercio y paso.",
 "waterloo": "Estación de Waterloo, el Southbank, teatros, London Eye y turismo: muchísima gente de paso, así que los hurtos y el antisocial inflan las cifras más que en el barrio residencial.",
 "bayswater": "Queensway, Paddington (estación y hospital St Mary's) y mucho turista: hurtos a personas y delitos en tiendas; el interior residencial es bastante más tranquilo.",
}
AREA_KM2 = math.pi * 1.609 ** 2


def nomis_density():
    url = "https://www.nomisweb.co.uk/api/v01/dataset/NM_2026_1.data.csv?date=latest&geography=TYPE151&measures=20100&select=geography_name,obs_value"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    rows = csv.reader(io.StringIO(urllib.request.urlopen(req, timeout=300).read().decode("utf-8")))
    next(rows)
    return {r[0]: float(r[1]) for r in rows if len(r) > 1 and r[1]}


def sample_points(lat, lng, step_km=0.55):
    pts, dlat = [], step_km / 111.2
    dlng = step_km / (111.2 * math.cos(math.radians(lat)))
    n = int(1.609 / step_km) + 1
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            if math.hypot(i * step_km, j * step_km) <= 1.609:
                pts.append((lat + i * dlat, lng + j * dlng))
    return pts


def lsoas_for(points):
    out = []
    for i in range(0, len(points), 100):
        chunk = points[i:i + 100]
        body = json.dumps({"geolocations": [{"longitude": lo, "latitude": la, "limit": 1, "radius": 500} for la, lo in chunk]}).encode()
        req = urllib.request.Request("https://api.postcodes.io/postcodes", data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
        r = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
        for x in r["result"]:
            res = (x.get("result") or [None])[0]
            out.append(res.get("lsoa21") or res.get("lsoa") if res else None)
        time.sleep(0.3)
    return out


def place_of(name):
    n = (name or "").lower()
    for label, keys in PLACES:
        if any(k in n for k in keys):
            return label
    return None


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
        if cr["cells"].get(key, {}).get("v") == 2:
            continue
        lat, lng = key.split(",")
        tot, cats, okm, places, streets = 0, collections.Counter(), 0, collections.Counter(), collections.Counter()
        for m in months:
            data = get("https://data.police.uk/api/crimes-street/all-crime?lat=%s&lng=%s&date=%s" % (lat, lng, m))
            time.sleep(0.12)
            if data is None:
                continue
            okm += 1
            tot += len(data)
            for c in data:
                cats[c.get("category", "other-crime")] += 1
                nm = ((c.get("location") or {}).get("street") or {}).get("name", "")
                pl = place_of(nm)
                if pl:
                    places[pl] += 1
                elif nm.startswith("On or near ") and "Parking" not in nm:
                    streets[nm[11:]] += 1
        if okm == 0:
            continue
        cr["cells"][key] = {"per_month": round(tot / okm), "cats": {k: round(v / okm, 1) for k, v in cats.most_common()}, "months_ok": okm, "v": 2,
                                "places": {k: round(v / okm, 1) for k, v in places.most_common()}, "streets": {k: round(v / okm, 1) for k, v in streets.most_common(3)}}
        try:
            lat_f, lng_f = float(lat), float(lng)
            ls_ = [x for x in lsoas_for(sample_points(lat_f, lng_f)) if x]
            cr["cells"][key]["_lsoas"] = collections.Counter(ls_).most_common()
        except Exception as e:  # noqa
            print("lsoa error", key, e, file=sys.stderr)
        done += 1
        if done % 20 == 0:
            save("data/crime.json", cr)

    # población y puntuación
    try:
        dens = nomis_density()
    except Exception as e:  # noqa
        print("sin densidad:", e, file=sys.stderr)
        dens = {}
    rates = {}
    for key, c in cr["cells"].items():
        ls_ = c.get("_lsoas") or []
        n = sum(k for _, k in ls_)
        ds = [(dens[nm], k) for nm, k in ls_ if nm in dens]
        if not n or not ds:
            continue
        c["residents"] = round(sum(d * k for d, k in ds) / sum(k for _, k in ds) * AREA_KM2, -2)
        w = sum(WEIGHTS.get(k, 0) * v for k, v in c["cats"].items())
        c["weighted"] = round(w)
        c["rate"] = round(w / max(c["residents"], 5000) * 1000, 2)
        rates[key] = c["rate"]
    order = sorted(rates, key=lambda k: rates[k])
    for i, k in enumerate(order):
        pct = i / max(len(order) - 1, 1)
        cr["cells"][k]["score"] = round(10 - 9 * pct, 1)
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
    zs = collections.defaultdict(list)
    for key, ds in cells.items():
        sc = cr["cells"].get(key, {}).get("score")
        if sc is not None:
            for d in ds:
                zs[d["zone"]].append(sc)
    cr["zones"] = {k: {"n": v["n"], "per_month": round(v["tot"] / v["n"]), "cats": {c: round(x / v["n"], 1) for c, x in v["cats"].most_common()}} for k, v in zones.items() if v["n"]}
    for k in cr["zones"]:
        if zs.get(k):
            cr["zones"][k]["score"] = round(sum(zs[k]) / len(zs[k]), 1)
    cr["notes"] = ZONE_NOTES
    cr["map"] = {d["id"]: cell_key(d) for d in act}
    cr["updated"] = dt.date.today().isoformat()
    save("data/crime.json", cr)
    print("celdas=%d nuevas=%d meses=%s" % (len(cr["cells"]), done, ",".join(months)))


if __name__ == "__main__":
    main()
