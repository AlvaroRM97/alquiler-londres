#!/usr/bin/env python3
"""Prueba: ¿qué datos de council tax trae la ficha de un anuncio de Rightmove?"""
import json, re, sys, urllib.request
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
d = json.load(open("data/listings.json"))
ids = [k for k, v in d.items() if v["state"] == "active"][:4] + [k for k, v in d.items() if v["zone"] == "bayswater"][:2]
out = []
for i in ids:
    url = "https://www.rightmove.co.uk/properties/" + i
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9"})
        body = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
        low = [m.start() for m in re.finditer(r"(?i)council ?tax", body)][:6]
        snips = [re.sub(r"\s+", " ", body[max(0, p - 80):p + 160]) for p in low[:4]]
        out.append({"id": i, "bytes": len(body), "hits": len(low), "snips": snips})
    except Exception as e:
        out.append({"id": i, "error": str(e)})
open("data/_probe.json", "w").write(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False)[:3000])
