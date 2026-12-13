import json, re, sys, urllib.request
sys.path.insert(0, "scripts")
import council
d = json.load(open("data/listings.json"))
ids = [k for k, v in d.items() if v["state"] == "active"][:6]
out = []
for i in ids:
    body = council.get("https://www.rightmove.co.uk/properties/" + i, retries=2)
    for m in council.INCL.finditer(body):
        s = max(0, m.start() - 120)
        out.append("%s :: %s" % (i, re.sub(r"\s+", " ", body[s:m.end() + 120])))
        break
    mm = council.BAND_FIELD.search(body)
    out.append("%s campo: %s" % (i, mm.group(1) if mm else None))
open("data/_probe3.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out)[:3000])
