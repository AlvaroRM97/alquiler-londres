import json, urllib.request, urllib.parse
UA={"User-Agent":"alquiler-londres/1.0"}
out=[]
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read().decode("utf-8","replace")
try:
    q=urllib.parse.quote('LSOA 2021 population weighted centroids owner:ONSGeography_data')
    j=json.loads(get("https://www.arcgis.com/sharing/rest/search?q=%s&f=json&num=15"%q))
    for r in j.get("results",[]): out.append("%s | %s | %s"%(r["title"],r["type"],r.get("url")))
except Exception as e: out.append("search ERR %s"%e)
open("data/_probe4.txt","w").write("\n".join(out)+"\n"); print("\n".join(out))
