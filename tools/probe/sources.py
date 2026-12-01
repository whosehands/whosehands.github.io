"""One-off: count what a few large archives hold (1895-1925 classical), to decide which to add. Prints only."""
import json, urllib.parse, urllib.request, re, time
UA = {"User-Agent": "WhoseHands-bot/1.0 (https://github.com/whosehands/whosehands.github.io)"}
def get(url, raw=False):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            b = r.read(); return b.decode("utf-8", "replace") if raw else json.loads(b)
    except Exception as e: return f"ERR {e}"
def ia(q, rows=0):
    d = get("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode({"q": q, "fl[]": ["identifier", "title", "creator", "year", "date"], "rows": rows, "output": "json"}, doseq=True))
    return d if isinstance(d, str) else d["response"]
print("== Internet Archive")
for q in ["collection:georgeblood", "collection:georgeblood AND year:[1895 TO 1925]", "collection:78rpm AND year:[1895 TO 1925]",
          "mediatype:audio AND year:[1895 TO 1925] AND (subject:opera OR subject:classical OR subject:aria)",
          "collection:georgeblood AND year:[1895 TO 1925] AND (subject:opera OR subject:classical OR subject:Classical OR title:aria)"]:
    r = ia(q); print(q, "->", r if isinstance(r, str) else r["numFound"])
for n in ["Chaliapin", "Shaliapin", "Chaliapine", "Slezak", "Moreschi", "Battistini", "Tamagno", "Melba", "Caruso", "Paderewski", "Kreisler", "Ysaye", "Pugno", "Joachim", "Sarasate", "Grieg", "Saint-Saens", "Destinn", "Lilli Lehmann", "Schumann-Heink"]:
    r = ia(f'mediatype:audio AND creator:"{n}" AND year:[1895 TO 1925]', 8)
    if isinstance(r, str): print(n, r); continue
    print(n, r["numFound"], [(d.get("identifier"), (d.get("title") or "")[:40], d.get("year")) for d in r["docs"][:4]])
    time.sleep(0.5)
print("== IA terms on a 78 item")
d = get("https://archive.org/metadata/78_la-donna-e-mobile_enrico-caruso_gbia0000000")
print(str(d)[:300] if isinstance(d, str) else {k: d.get("metadata", {}).get(k) for k in ["licenseurl", "rights", "collection", "year"]})
print("== Gallica (SRU)")
for q in ['dc.type all "sonore" and dc.publisher all "Fonotipia"', 'gallica all "Fonotipia"', 'dc.type all "enregistrement sonore" and dc.date < "1926"']:
    t = get("https://gallica.bnf.fr/SRU?" + urllib.parse.urlencode({"operation": "searchRetrieve", "version": "1.2", "query": q, "maximumRecords": 3}), raw=True)
    m = re.search(r"<srw:numberOfRecords>(\d+)", t or "")
    print(q, "->", m.group(1) if m else t[:300])
    for x in re.findall(r"<dc:title>([^<]+)", t)[:3]: print("   ", x[:90])
    for x in re.findall(r"<dc:rights[^>]*>([^<]+)", t)[:4]: print("   rights:", x[:90])
    for x in re.findall(r"<dc:identifier>([^<]+)", t)[:2]: print("   id:", x)
print("== DNB (SRU, digitised shellac)")
for q in ["mat=sound and dnb.dig=true", "tit=Schellackplatte", "Berliner and mat=sound"]:
    t = get("https://services.dnb.de/sru/dnb?" + urllib.parse.urlencode({"version": "1.1", "operation": "searchRetrieve", "query": q, "recordSchema": "oai_dc", "maximumRecords": 2}), raw=True)
    m = re.search(r"<numberOfRecords>(\d+)", t or "")
    print(q, "->", m.group(1) if m else t[:300])
