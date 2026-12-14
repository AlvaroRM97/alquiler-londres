#!/usr/bin/env python3
"""Busca el identificador de Rightmove para un nombre de zona (consulta de ayuda)."""
import json, re, sys, urllib.parse, urllib.request
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36")
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-GB,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.geturl(), r.read().decode("utf-8", "replace")
out = []
for q in [x.strip() for x in sys.argv[1].split(",") if x.strip()]:
    out.append("=== " + q)
    # 1) typeahead (formato histórico: trozos de 2 letras)
    u = q.upper().replace(" ", "")
    parts = "/".join(u[i:i+2] for i in range(0, len(u), 2))
    for url in ["https://www.rightmove.co.uk/typeAhead/uknostoreyAhead/" + parts + "/",
                "https://www.rightmove.co.uk/typeAhead/uknostoreyAhead?query=" + urllib.parse.quote(q)]:
        try:
            final, body = get(url)
            out.append("TYPEAHEAD " + url + " -> " + body[:1500].replace("\n", " "))
        except Exception as e:
            out.append("TYPEAHEAD " + url + " ERROR " + str(e))
    # 2) búsqueda por nombre: Rightmove redirige a la zona
    for url in ["https://www.rightmove.co.uk/property-to-rent/" + urllib.parse.quote(q.replace(" ", "-")) + ".html",
                "https://www.rightmove.co.uk/property-to-rent/find.html?searchLocation=" + urllib.parse.quote(q) + "&useLocationIdentifier=false&locationIdentifier=&rent=To+rent&radius=0.0"]:
        try:
            final, body = get(url)
            ids = sorted(set(re.findall(r'(?:REGION|STATION|OUTCODE|POSTCODE)(?:%5E|\^)\d+', body)))[:15]
            m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', body, re.S)
            info = ""
            if m:
                sr = json.loads(m.group(1))["props"]["pageProps"]["searchResults"]
                info = json.dumps({k: sr.get(k) for k in ("location", "searchLocation", "resultCount", "locationIdentifier") if k in sr}, ensure_ascii=False)[:600]
            out.append("SEARCH " + url + "\n  final=" + final + "\n  ids=" + str(ids) + "\n  " + info)
        except Exception as e:
            out.append("SEARCH " + url + " ERROR " + str(e))

open("data/_resolver.txt", "w", encoding="utf-8").write("\n\n".join(out) + "\n")
print("\n\n".join(out))
# 1796302399
# 1796753767
