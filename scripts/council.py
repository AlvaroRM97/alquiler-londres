#!/usr/bin/env python3
"""Council tax: municipio de cada piso, banda anunciada (si la hay) y tarifas oficiales del año."""
import datetime as dt, io, json, os, re, sys, time, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
BUDGET = int(os.environ.get("COUNCIL_BUDGET", "900"))
FALLBACK = {"year": "2026-27", "gla": 510.51, "boroughs": {  # Band D propio de cada municipio, sin GLA
    "Camden": 1697.04, "Hackney": 1549.79, "Hammersmith and Fulham": 1009.00, "Southwark": 1456.75,
    "Tower Hamlets": 1327.27, "Wandsworth": 517.70, "Westminster": 539.04}}


def load(p, d):
    p = os.path.join(ROOT, p)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d


def save(p, data):
    with open(os.path.join(ROOT, p), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def get(url, binary=False, data=None, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9", "Content-Type": "application/json"})
            b = urllib.request.urlopen(req, timeout=60).read()
            return b if binary else b.decode("utf-8", "replace")
        except Exception as e:  # noqa
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(str(last))


def update_rates():
    cur = load("data/council_rates.json", None)
    t = dt.date.today()
    y = t.year if t.month >= 4 else t.year - 1
    for yy in (y, y - 1):
        slug = "council-tax-levels-set-by-local-authorities-in-england-%d-to-%d" % (yy, yy + 1)
        try:
            page = get("https://www.gov.uk/government/statistics/" + slug)
            links = [u for u in sorted(set(re.findall(r'https://assets\.publishing\.service\.gov\.uk/[^"\s]+\.ods', page))) if "Tables" in u or "Table_1-9" in u or "Tables_1-9" in u]
            if not links:
                continue
            z = zipfile.ZipFile(io.BytesIO(get(links[0], True)))
            x = z.read("content.xml").decode("utf-8")
            m = re.search(r'<table:table table:name="Table_8a".*?</table:table>', x, re.S)
            boroughs, gla = {}, None
            for tr in re.findall(r"<table:table-row.*?</table:table-row>", m.group(0), re.S):
                c = re.findall(r"<text:p>([^<]*)</text:p>", tr)
                if len(c) >= 8 and c[3] in ("ILB", "OLB") and c[1].startswith("E09"):
                    boroughs[c[2].strip()] = float(c[7].replace(",", ""))
                if len(c) >= 7 and c[2].strip() == "Greater London Authority" and gla is None and c[3] == "GLA":
                    gla = float(c[6].replace(",", ""))
            if len(boroughs) >= 30 and gla:
                cur = {"year": "%d-%02d" % (yy, (yy + 1) % 100), "gla": gla, "boroughs": boroughs, "source": links[0]}
                save("data/council_rates.json", cur)
                return cur
        except Exception as e:  # noqa
            print("tarifas %s: %s" % (slug, e), file=sys.stderr)
    if cur is None:
        cur = FALLBACK
        save("data/council_rates.json", cur)
    return cur


BAND_FIELD = re.compile(r"<dt[^>]*>\s*Council Tax:?\s*</dt>\s*<dd[^>]*>([^<]+)</dd>", re.I)
BAND_TEXT = [re.compile(r"council\s*tax\s*band\s*[:\-]?\s*([A-H])\b", re.I),
             re.compile(r"council\s*tax\s*[:\-]\s*band\s*([A-H])\b", re.I),
             re.compile(r"\bband\s*([A-H])\b[^<]{0,40}council\s*tax", re.I)]
INCL = re.compile(r"council\s*tax[^<.]{0,40}(included|inclusive)|(included|inclusive)[^<.]{0,40}council\s*tax|bills[^<.]{0,30}incl[^<.]{0,40}council\s*tax", re.I)


def parse_page(body):
    body = re.sub(r"<script.*?</script>", "", body, flags=re.S | re.I)
    band, src = None, None
    m = BAND_FIELD.search(body)
    if m:
        v = m.group(1).strip()
        mm = re.match(r"(?:council tax )?band\s*([A-H])\b", v, re.I)
        if mm:
            band, src = mm.group(1).upper(), "Rightmove"
    if not band:
        for rx in BAND_TEXT:
            mm = rx.search(body)
            if mm:
                band, src = mm.group(1).upper(), "descripción"
                break
    return band, src, bool(INCL.search(body))


def main():
    rates = update_rates()
    ls = load("data/listings.json", {})
    co = load("data/council.json", {})
    act = [d for d in ls.values() if d.get("state") == "active" and d.get("lat") is not None]
    # 1) municipio y código postal
    need = [d for d in act if not (co.get(d["id"]) or {}).get("borough")]
    for i in range(0, len(need), 100):
        chunk = need[i:i + 100]
        body = json.dumps({"geolocations": [{"longitude": d["lng"], "latitude": d["lat"], "limit": 1, "radius": 300} for d in chunk]}).encode()
        try:
            res = json.loads(get("https://api.postcodes.io/postcodes", data=body))["result"]
        except Exception as e:  # noqa
            print("postcodes.io:", e, file=sys.stderr)
            break
        for d, r in zip(chunk, res):
            rr = (r.get("result") or [{}])[0]
            e = co.setdefault(d["id"], {})
            if rr.get("admin_district"):
                e["borough"], e["postcode"] = rr["admin_district"], rr.get("postcode", "")
    save("data/council.json", co)
    # 2) banda anunciada en la ficha
    t0 = time.time()
    todo = [d for d in act if (co.get(d["id"]) or {}).get("v") != 2]
    todo.sort(key=lambda d: d.get("first_seen", ""), reverse=True)
    done = 0
    for d in todo:
        if time.time() - t0 > BUDGET:
            break
        try:
            body = get(d["url"], retries=2)
        except Exception:
            continue
        band, src, incl = parse_page(body)
        e = co.setdefault(d["id"], {})
        e.update(v=2, checked=dt.date.today().isoformat(), band=band, band_src=src, included=incl)
        done += 1
        if done % 25 == 0:
            save("data/council.json", co)
        time.sleep(1.2)
    save("data/council.json", co)
    left = len([1 for d in act if (co.get(d["id"]) or {}).get("v") != 2])
    withband = sum(1 for e in co.values() if e.get("band"))
    print("tarifas=%s municipios=%d fichas_leidas=%d pendientes=%d con_banda=%d" % (rates.get("year"), len(rates.get("boroughs", {})), done, left, withband))


if __name__ == "__main__":
    main()
