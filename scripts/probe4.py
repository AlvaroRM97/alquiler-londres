import json, urllib.request
body = json.dumps({"geolocations": [{"longitude": -0.19, "latitude": 51.51, "limit": 1, "radius": 400}, {"longitude": -0.0235, "latitude": 51.5054, "limit": 1, "radius": 400}]}).encode()
req = urllib.request.Request("https://api.postcodes.io/postcodes", data=body, headers={"Content-Type": "application/json", "User-Agent": "alquiler-londres/1.0"})
r = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
out = [json.dumps(r["result"][0]["result"][0], ensure_ascii=False)[:1500]]
open("data/_probe4.txt", "w").write("\n".join(out) + "\n"); print(out[0])
