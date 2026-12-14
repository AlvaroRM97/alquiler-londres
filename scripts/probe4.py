import json, urllib.request, re
UA={"User-Agent":"alquiler-londres/1.0"}
out=[]
def get(u): return urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=90).read().decode("utf-8","replace")
try:
    j=json.loads(get("https://www.nomisweb.co.uk/api/v01/dataset/def.sdmx.json?search=*density*"))
    for d in j["structure"]["keyfamilies"]["keyfamily"][:20]:
        out.append("%s | %s"%(d["id"],d["name"]["value"]))
except Exception as e: out.append("ERR %s"%e)
open("data/_probe4.txt","w").write("\n".join(out)+"\n"); print("\n".join(out))
