import json, urllib.request, urllib.parse
UA = {"User-Agent": "WhoseHands-bot/1.0 (https://github.com/whosehands/whosehands.github.io)"}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r: return json.load(r)
for i in ["78_ernani-o-dei-verdanni-miei_mattia-battistini-verdi-carlo-sabajno_gbia7028007a", "78_dominesalvumfacpontificem_320_12", "78_down-the-petersky-moscow-street-song_feodor-chaliapin-chaliapin_gbia0005696a"]:
    d = get("https://archive.org/metadata/" + i)
    print("==", i); print(json.dumps(d.get("metadata"), ensure_ascii=False)[:2500])
    for f in d.get("files", []): print("  ", f.get("name"), f.get("format"), f.get("source"), f.get("length"), f.get("size"))
    print("  server", d.get("server"), d.get("dir"))
q = "collection:georgeblood AND year:[1895 TO 1925]"
d = get("https://archive.org/services/search/v1/scrape?" + urllib.parse.urlencode({"q": q, "fields": "identifier,title,creator,year,date,subject,publisher,description,external-identifier,collection,language,notes", "count": 100}))
print("== scrape total", d.get("total"), "cursor", bool(d.get("cursor")))
for x in d["items"][:25]: print(json.dumps(x, ensure_ascii=False)[:600])
