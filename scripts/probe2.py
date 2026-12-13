#!/usr/bin/env python3
import io, json, re, sys, urllib.request, zipfile
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
out = []
def get(url, binary=False, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Content-Type": "application/json"})
    b = urllib.request.urlopen(req, timeout=60).read()
    return b if binary else b.decode("utf-8", "replace")
try:
    page = get("https://www.gov.uk/government/statistics/council-tax-levels-set-by-local-authorities-in-england-2026-to-2027")
    links = sorted(set(re.findall(r'https://assets\.publishing\.service\.gov\.uk/[^"\s]+\.(?:ods|xlsx|csv)', page)))
    out.append("LINKS " + json.dumps(links))
    for u in links:
        try:
            b = get(u, True)
            out.append("FILE %s %d bytes" % (u, len(b)))
            if u.endswith(".ods"):
                z = zipfile.ZipFile(io.BytesIO(b)); x = z.read("content.xml").decode("utf-8")
                names = re.findall(r'<table:table table:name="([^"]+)"', x)
                out.append("  hojas: " + ", ".join(names))
                for nm in names:
                    m = re.search(r'<table:table table:name="%s".*?</table:table>' % re.escape(nm), x, re.S)
                    t = m.group(0)
                    for tr in re.findall(r"<table:table-row.*?</table:table-row>", t, re.S):
                        txt = "|".join(re.findall(r"<text:p>([^<]*)</text:p>", tr))
                        if re.search(r"Tower Hamlets|Wandsworth|Westminster|Camden|Hackney|Hammersmith|Southwark|Band D \(|Authority", txt):
                            out.append("  [%s] %s" % (nm, txt[:230]))
        except Exception as e:
            out.append("  ERROR " + u + " " + str(e))
except Exception as e:
    out.append("ERROR pagina " + str(e))
try:
    d = json.load(open("data/listings.json")); v = [x for x in d.values() if x.get("lat")][:3]
    body = json.dumps({"geolocations": [{"longitude": x["lng"], "latitude": x["lat"], "limit": 1} for x in v]}).encode()
    r = json.loads(get("https://api.postcodes.io/postcodes", data=body))
    for x, res in zip(v, r["result"]):
        rr = (res["result"] or [{}])[0]
        out.append("POSTCODE %s -> %s | %s | %s" % (x["address"][:30], rr.get("postcode"), rr.get("admin_district"), rr.get("admin_ward")))
except Exception as e:
    out.append("ERROR postcodes " + str(e))
open("data/_probe2.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out)[:4000])
