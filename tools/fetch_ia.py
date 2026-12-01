"""List early classical 78s on the Internet Archive. Runs on GitHub Actions (archive.org isn't reachable from everywhere).

Only discs the Archive digitized itself from the original 78s (identifiers starting "78_", in its "78rpm" collection: the
Great 78 Project and the Archive's own opera transfers), dated 1895-1925. Uploaded CD and LP reissues are left out: a
modern remastering can carry its own rights. Recordings made before 1926 are public domain in the US.

Step 1 (--list, monthly): searches the Archive and keeps the sides whose writer is a classical composer (or whose genre is
opera or classical), in sources/ia-78s.json: id, title, performers, writers, date, genre, label, matrix, catalog, notes.
Step 2 (default after step 1, and on every run until done): opens each kept item once to find its playable MP3 (the
Archive's restored copy when there is one) and its length, in sources/ia-media.json. Resumable: it stops after
--minutes and carries on next run.
Step 3 (every run, quick once done): looks up each performer's birth and death years on Wikidata (CC0), in
sources/ia-people.json, so tools/select_ia.py can drop a side whose date can't be right (the Archive sometimes gives the
year of a later pressing: a Tamagno record "from 1923", 18 years after he died).
"""
import json, re, sys, time, urllib.parse, urllib.request, html
sys.path.insert(0, "tools")
from music_names import composer_of, fold

UA = {"User-Agent": "WhoseHands-bot/1.0 (https://github.com/whosehands/whosehands.github.io)"}
def get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r: return json.load(r)
        except Exception as e:
            print("retry", i, e, flush=True); time.sleep(10 * (i + 1))
    return None
def load(p, d):
    try: return json.load(open(p, encoding="utf-8"))
    except FileNotFoundError: return d
def as_list(v): return v if isinstance(v, list) else ([v] if v else [])
def text(v): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", " ".join(as_list(v))))).strip()

# composer spellings the Archive's labels use
SPELL = {"korsakow": "korsakov", "korsakoff": "korsakov", "tschaikowsky": "tchaikovsky", "tschaikowski": "tchaikovsky", "tchaikowsky": "tchaikovsky",
         "tschaikovsky": "tchaikovsky", "rachmaninov": "rachmaninoff", "rachmaninow": "rachmaninoff", "moussorgsky": "mussorgsky", "moussorgski": "mussorgsky"}
def composer(raw):
    raw = re.sub(r"^\(?\d\)?\s*-\s*", "", raw.strip())               # "(2) - Rameau"
    raw = re.sub(r",?\s*op\.?\s*\d.*$", "", raw, flags=re.I).strip()  # "Chopin, Op. 64, No. 1"
    words_ = raw.split()
    if words_:
        last = fold(words_[-1])
        for a, b in SPELL.items():
            if last.endswith(a): words_[-1] = last[: len(last) - len(a)] + b
    return composer_of(" ".join(words_))

def split_names(seg, creators):
    """'Verdi COMM.; Mo direttore' -> (['Verdi'], 'COMM.; Mo direttore'): names are the Archive's creators, the rest is how
    the label describes the performance ("Tenor with piano", "Violin Solo; Piano accomp.")"""
    names, rest = [], []
    for part in seg.split(";"):
        p = part.strip()
        if not p: continue
        if rest: rest.append(p); continue
        best = max((c for c in creators if fold(p).startswith(fold(c))), key=len, default=None)
        if best:
            names.append(best)
            if p[len(best):].strip(): rest.append(p[len(best):].strip())
        elif not names: names.append(p)
        else: rest.append(p)
    return names, "; ".join(rest)

FIELDS = "identifier,title,creator,date,year,description,genre,subject,publisher,language,external-identifier,notes,voice-range,instruments,collection,publisher-catalog-number"
def list_items():
    out, cursor, n = [], None, 0
    q = "collection:78rpm AND identifier:78_* AND (year:[1895 TO 1925] OR date:[1895-01-01 TO 1925-12-31])"
    while True:
        params = {"q": q, "fields": FIELDS, "count": 10000}
        if cursor: params["cursor"] = cursor
        d = get("https://archive.org/services/search/v1/scrape?" + urllib.parse.urlencode(params))
        if not d: sys.exit("search failed")
        for it in d.get("items", []):
            n += 1
            desc = text(it.get("description"))
            creators = [c.strip() for c in as_list(it.get("creator")) if c and c.strip()]
            body = desc.split("Digitized at")[0]
            m = re.search(r"Performer:\s*(.*?)\s*(?:Writer:\s*(.*))?$", body)
            if m:
                performers, prest = split_names(m.group(1), creators)
                writers, wrest = split_names(m.group(2) or "", creators)
                role_text = (wrest if m.group(2) else prest).strip(" .;")
                performers = [p for p in performers if p.lower() != "none listed"]
                # the creator list keeps the soloist first ("Efrem Zimbalist", "Sam Chotzinoff"); the description sometimes doesn't
                order = {fold(c): i for i, c in enumerate(creators)}
                performers.sort(key=lambda p: order.get(fold(p), 99))
            else:   # the Archive's own opera transfers: creators only, composer among them
                writers = [c for c in creators if composer(c)]
                performers = [c for c in creators if c not in writers]
                role_text = " ".join(as_list(it.get("voice-range")) + as_list(it.get("instruments")))
            comps = [c for c in (composer(w) for w in writers) if c]
            genre = " ".join(as_list(it.get("genre")) + as_list(it.get("subject")))
            if not comps and not re.search(r"(?i)\bopera|classical|art song|lieder\b", genre): continue
            date = str(it.get("date") or it.get("year") or "")
            out.append({"id": it["identifier"], "title": text(it.get("title")), "performers": performers, "writers": writers, "composers": comps,
                        "date": date[:10], "genre": genre[:200], "roleText": role_text[:300], "label": text(it.get("publisher"))[:60],
                        "language": as_list(it.get("language"))[:2], "matrix": re.sub(r"^urn:matrix_no:", "", " ".join(as_list(it.get("external-identifier"))))[:60],
                        "catalog": text(it.get("publisher-catalog-number"))[:40], "notes": text(it.get("notes"))[:300],
                        "collections": [c for c in as_list(it.get("collection")) if c in ("georgeblood", "78-opera")]})
        cursor = d.get("cursor")
        print(n, "searched,", len(out), "kept", flush=True)
        if not cursor: break
        time.sleep(1)
    json.dump(out, open("sources/ia-78s.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(out), "classical sides listed of", n, flush=True)

def find_media(minutes):
    items = load("sources/ia-78s.json", [])
    media = load("sources/ia-media.json", {})
    todo = [it["id"] for it in items if it["id"] not in media]
    print(len(todo), "items still to open", flush=True)
    stop = time.time() + minutes * 60
    for i, ident in enumerate(todo):
        if time.time() > stop: break
        d = get("https://archive.org/metadata/" + urllib.parse.quote(ident), tries=3)
        if d is None: continue
        mp3 = [f for f in d.get("files", []) if f.get("name", "").lower().endswith(".mp3")]
        # the restored copy, else the engineer's preferred transfer (the friendly file name), else any MP3
        pick = (next((f for f in mp3 if "restored" in f["name"].lower()), None) or next((f for f in mp3 if not f["name"].startswith("_")), None)
                or (mp3[0] if mp3 else None))
        secs = None
        if pick:
            ln = str(pick.get("length") or "")
            secs = (int(ln.split(":")[0]) * 60 + int(ln.split(":")[1])) if re.match(r"^\d+:\d\d$", ln) else (round(float(ln)) if re.match(r"^[\d.]+$", ln) else None)
        media[ident] = {"file": pick["name"], "seconds": secs} if pick else {}
        if i % 200 == 199:
            json.dump(media, open("sources/ia-media.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
            print(i + 1, "opened", flush=True)
        time.sleep(0.25)
    json.dump(media, open("sources/ia-media.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(sum(1 for v in media.values() if v.get("file")), "with an MP3;", len([t for t in todo if t not in media]), "left for the next run", flush=True)

def find_people():
    items = load("sources/ia-78s.json", [])
    people = load("sources/ia-people.json", {})
    names = sorted({p.strip() for it in items for p in it["performers"] if p.strip()} - set(people))
    names = [n for n in names if 3 < len(n) < 60 and '"' not in n and "\\" not in n]
    print(len(names), "performers to look up on Wikidata", flush=True)
    MUSIC = re.compile(r"(?i)sing|soprano|tenor|baritone|bass|contralto|mezzo|castrato|opera|violin|cell|pian|conduct|music|organ|flaut|flute|harp|compos|kapellmeister")
    for i in range(0, len(names), 40):
        batch = names[i:i + 40]
        vals = " ".join('"%s"@en "%s"@de "%s"@fr "%s"@it' % (n, n, n, n) for n in batch)
        q = ('SELECT ?name ?p ?b ?d ?occLabel ?links WHERE { VALUES ?name { %s } ?p rdfs:label ?name; wdt:P31 wd:Q5. '
             'OPTIONAL { ?p wdt:P569 ?b } OPTIONAL { ?p wdt:P570 ?d } OPTIONAL { ?p wdt:P106 ?occ } OPTIONAL { ?p wikibase:sitelinks ?links } '
             'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } }') % vals
        d = get("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q, "format": "json"}), tries=3)
        if d is None: continue
        found = {}
        for b in d.get("results", {}).get("bindings", []):
            n = b["name"]["value"]; qid = b["p"]["value"].rsplit("/", 1)[-1]
            e = found.setdefault(n, {}).setdefault(qid, {"qid": qid, "born": None, "died": None, "music": False, "links": 0})
            if "b" in b: e["born"] = int(b["b"]["value"][:4]) if re.match(r"\d{4}", b["b"]["value"]) else e["born"]
            if "d" in b: e["died"] = int(b["d"]["value"][:4]) if re.match(r"\d{4}", b["d"]["value"]) else e["died"]
            if MUSIC.search(b.get("occLabel", {}).get("value", "")): e["music"] = True
            if "links" in b: e["links"] = int(b["links"]["value"])
        for n in batch:
            cands = [e for e in found.get(n, {}).values() if e["music"]]
            # one musician by that name, or one far better known than the others: otherwise we can't tell who it is
            cands.sort(key=lambda e: -e["links"])
            people[n] = cands[0] if cands and (len(cands) == 1 or cands[0]["links"] >= 3 * max(1, cands[1]["links"])) else None
        time.sleep(1.5)
    json.dump(people, open("sources/ia-people.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(sum(1 for v in people.values() if v), "performers found on Wikidata of", len(people), flush=True)

if "--list" in sys.argv: list_items()
find_people()
minutes = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--minutes=")), 100)
find_media(minutes)
