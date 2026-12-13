import json, re, sys
sys.path.insert(0, "scripts")
import council
d = json.load(open("data/listings.json"))
act = [k for k, v in d.items() if v["state"] == "active"]
ids = act[:3] + act[100:102] + act[300:301]
out = []
for i in ids:
    try:
        body = council.get("https://www.rightmove.co.uk/properties/" + i, retries=2)
    except Exception:
        continue
    for m in re.finditer(r'(?:\\)?"livingCosts(?:\\)?"\s*:\s*\{.{0,400}', body):
        out.append("%s LIVING: %s" % (i, re.sub(r"\s+", " ", m.group(0))[:420])); break
    for m in re.finditer(r'councilTax[A-Za-z]*(?:\\)?"\s*:\s*[^,}]{1,40}', body):
        out.append("%s KEY: %s" % (i, m.group(0)[:80]))
open("data/_probe3.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out)[:3000])
