#!/usr/bin/env python3
"""Lee las búsquedas de Rightmove de zones.json y actualiza data/listings.json."""
import json, os, re, sys, time, urllib.parse, urllib.request, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_PCM = 2500
MAX_BEDS = 1
PAGE = 24
MAX_PAGES = 20
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
NEXT = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)
SHARED = re.compile(r"\b(room in|single room|double room|twin room|house ?share|flat ?share|shared (house|flat)|room to rent)\b", re.I)
NOTHOME = re.compile(r"(parking|garage|storage|\bland\b|commercial|\boffice)", re.I)


def load(path, default):
    p = os.path.join(ROOT, path)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def save(path, data):
    p = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def fetch(url):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9",
                                                       "Accept": "text/html,application/xhtml+xml"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa
            last = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"no se pudo leer la página: {last}")


def with_index(url, i):
    parts = urllib.parse.urlsplit(url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if k != "index"]
    q.append(("index", str(i)))
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(q, safe="^%"), ""))


def page_data(html):
    m = NEXT.search(html)
    if not m:
        raise RuntimeError("la página no trae __NEXT_DATA__ (¿bloqueo de Rightmove?)")
    sr = json.loads(m.group(1))["props"]["pageProps"]["searchResults"]
    props = list(sr.get("properties", [])) + list(sr.get("additionalProperties", []) or [])
    count = int(str(sr.get("resultCount", "0")).replace(",", "") or 0)
    return props, count


def pcm(p):
    pr = p.get("price") or {}
    amt = pr.get("amount")
    if amt is None:
        return None
    freq = (pr.get("frequency") or "monthly").lower()
    if freq.startswith("week"):
        return round(amt * 52 / 12)
    if freq.startswith("year") or freq.startswith("annual"):
        return round(amt / 12)
    return round(amt)


def normalise(p, zone):
    price = pcm(p)
    beds = p.get("bedrooms")
    text = " ".join(str(x or "") for x in (p.get("propertyTypeFullDescription"), p.get("propertySubType"),
                                            p.get("summary"), p.get("displayAddress")))
    if price is None or price > MAX_PCM or price < 500:
        return "precio"
    if beds is not None and beds > MAX_BEDS:
        return "dormitorios"
    if NOTHOME.search(str(p.get("propertySubType") or "") + " " + str(p.get("propertyTypeFullDescription") or "")):
        return "no vivienda"
    sub = str(p.get("propertySubType") or "").lower()
    if "share" in sub or sub in ("room", "house share", "flat share") or SHARED.search(text):
        return "habitación"
    kind = "studio" if (beds == 0 or "studio" in text.lower()) else "1bed"
    upd = p.get("listingUpdate") or {}
    loc = p.get("location") or {}
    size = None
    ds = str(p.get("displaySize") or "")
    m = re.search(r"([\d,\.]+)\s*sq\.?\s*(ft|m)", ds, re.I)
    if m:
        try:
            v = float(m.group(1).replace(",", ""))
            size = round(v * 10.764) if m.group(2).lower() == "m" else round(v)
        except ValueError:
            size = None
    feats = [str(x.get("description") if isinstance(x, dict) else x) for x in (p.get("keyFeatures") or []) if x][:6]
    alltext = (text + " " + " ".join(feats)).lower()
    return {
        "lat": loc.get("latitude"),
        "lng": loc.get("longitude"),
        "size": size,
        "available": str(p.get("letAvailableDate") or "")[:10],
        "features": feats,
        "furnished": ("furnished" in alltext and "unfurnished" not in alltext and "part-furnished" not in alltext),
        "bills": bool(re.search(r"bills? included|all bills|inclusive of bills", alltext)),
        "id": str(p["id"]),
        "zone": zone["id"],
        "address": p.get("displayAddress") or "",
        "price": price,
        "beds": beds,
        "type": kind,
        "subtype": p.get("propertyTypeFullDescription") or p.get("propertySubType") or "",
        "agent": (p.get("customer") or {}).get("brandTradingName") or "",
        "summary": (p.get("summary") or "").strip()[:300],
        "listed": (upd.get("listingUpdateDate") or p.get("firstVisibleDate") or "")[:10],
        "update_reason": upd.get("listingUpdateReason") or "",
        "coliving": bool(re.search(r"co-?living", text, re.I)),
        "image": (p.get("propertyImages") or {}).get("mainImageSrc") or "",
        "url": "https://www.rightmove.co.uk/properties/" + str(p["id"]),
    }


def scan_zone(zone):
    seen, tot, pages = {}, 0, 0
    for u in [zone["url"]] + list(zone.get("extra_urls", [])):
        s_, t_, p_ = scan_url(zone, u)
        seen.update(s_)
        tot += t_
        pages += p_
    return seen, tot, pages


def scan_url(zone, url):
    seen, excluded, total = {}, 0, None
    for n in range(MAX_PAGES):
        html = fetch(with_index(url, n * PAGE))
        if n == 0 and os.environ.get("SAVE_SAMPLE"):
            props, _ = page_data(html)
            save("data/_muestra.json", props[:2])
        props, count = page_data(html)
        if total is None:
            total = count
        for p in props:
            r = normalise(p, zone)
            if isinstance(r, dict):
                seen[r["id"]] = r
            else:
                excluded += 1
        if not props or (n + 1) * PAGE >= total:
            break
        time.sleep(1.5)
    if total and not seen and not excluded:
        raise RuntimeError("0 anuncios leídos con resultados > 0")
    return seen, total or 0, n + 1


def main():
    today = dt.date.today().isoformat()
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    zones = load("zones.json", [])
    db = load("data/listings.json", {})
    status = {"updated": now, "zones": {}, "new": [], "reduced": [], "gone": []}
    for z in zones:
        info = {"name": z["name"], "ok": False}
        status["zones"][z["id"]] = info
        if not z.get("url"):
            info["error"] = "sin enlace"
            continue
        try:
            seen, total, pages = scan_zone(z)
        except Exception as e:  # noqa
            info["error"] = str(e)
            print(f"[{z['name']}] ERROR: {e}", file=sys.stderr)
            continue
        info.update(ok=True, total_rightmove=total, pages=pages, kept=len(seen))
        known_active = [d for d in db.values() if d["zone"] == z["id"] and d.get("state") == "active"]
        for lid, r in seen.items():
            old = db.get(lid)
            if old is None:
                r.update(first_seen=today, last_seen=today, state="active", prev_price=None, reduced_on=None)
                db[lid] = r
                status["new"].append(lid)
            else:
                if r["price"] < old["price"]:
                    old["prev_price"], old["reduced_on"] = old["price"], today
                    status["reduced"].append(lid)
                elif r["price"] > old["price"]:
                    old["prev_price"], old["reduced_on"] = None, None
                for k in ("address", "price", "type", "subtype", "agent", "summary", "listed", "coliving", "image", "update_reason", "lat", "lng", "size", "available", "features", "furnished", "bills"):
                    old[k] = r[k]
                old["last_seen"], old["state"] = today, "active"
        # retirados: solo si el escaneo ha encontrado al menos el 70 % de lo conocido
        if known_active:
            found = sum(1 for d in known_active if d["id"] in seen)
            if found / len(known_active) >= 0.7:
                for d in known_active:
                    if d["id"] not in seen:
                        d["state"], d["gone_on"] = "gone", today
                        status["gone"].append(d["id"])
            else:
                info["warning"] = f"solo {found}/{len(known_active)} conocidos: no se marca nada como retirado"
    save("data/listings.json", db)
    save("data/status.json", status)
    # resumen para el aviso por email
    lines = []
    for lid in status["new"]:
        d = db[lid]
        zn = next((z["name"] for z in zones if z["id"] == d["zone"]), d["zone"])
        lines.append(f"NUEVO · £{d['price']:,}/mes · {'Estudio' if d['type']=='studio' else '1 dormitorio'} · {zn} · {d['address']}\n  {d['url']}")
    for lid in status["reduced"]:
        d = db[lid]
        lines.append(f"REBAJA · £{d['prev_price']:,} → £{d['price']:,}/mes · {d['address']}\n  {d['url']}")
    errs = [f"{v['name']}: {v['error']}" for v in status["zones"].values() if v.get("error") and v["error"] != "sin enlace"]
    if errs:
        lines.append("ERRORES DE LECTURA:\n  " + "\n  ".join(errs))
    out = os.path.join(ROOT, "data", "_aviso.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n\n".join(lines))
    print(f"nuevos={len(status['new'])} rebajados={len(status['reduced'])} retirados={len(status['gone'])} errores={len(errs)}")
    if errs and not any(v["ok"] for v in status["zones"].values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
