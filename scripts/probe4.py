import json, re, urllib.request, urllib.parse
UA = {"User-Agent": "alquiler-londres/1.0"}
out = []
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read().decode("utf-8", "replace")
for name, u in [
    ("nomis", "https://www.nomisweb.co.uk/api/v01/dataset/NM_2021_1.data.csv?date=latest&geography=TYPE151&c2021_restype_3=0&measures=20100&select=geography_code,geography_name,obs_value&RecordLimit=5"),
    ("arcgis_list", "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services?f=json"),
]:
    try:
        b = get(u)
        if name == "arcgis_list":
            names = [s["name"] for s in json.loads(b).get("services", []) if re.search(r"LSOA.*(PWC|Centroid)|(PWC|Centroid).*LSOA", s["name"], re.I)]
            out.append("%s: %s" % (name, names[:30]))
        else:
            out.append("%s: %s" % (name, b[:600].replace("\n", " | ")))
    except Exception as e:
        out.append("%s ERROR %s" % (name, e))
# ejemplo de calles/lugares en una celda
try:
    j = json.loads(get("https://data.police.uk/api/crimes-street/all-crime?lat=51.51&lng=-0.19&date=2026-10"))
    import collections
    c = collections.Counter(x["location"]["street"]["name"] for x in j)
    out.append("calles: %d delitos; %s" % (len(j), c.most_common(12)))
except Exception as e:
    out.append("police ERROR %s" % e)
open("data/_probe4.txt", "w").write("\n".join(out) + "\n"); print("\n".join(out)[:3000])
