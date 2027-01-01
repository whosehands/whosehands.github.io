"""Turn the Internet Archive's early classical 78s into records for the catalog (run before build_records.py).

Reads sources/ia-78s.json and sources/ia-media.json (tools/fetch_ia.py) and data/ia-titles.json (hand-fixed titles, for
the few old uploads whose titles lost their spaces: "Dominesalvumfacpontificem").
Keeps a side when:
  - its writer is a classical composer and it isn't dance, popular, comic, sacred-song or band music;
  - it was recorded 1895-1925 (public domain in the US). For 1924-1925 the label must say it's an acoustic recording,
    so an electrical recording from 1926 or later with a wrong date can't slip in;
  - it has one piece on it (a side with "1. Gavotte 2. Tambourin" has no single answer);
  - it isn't already in the game from the Library of Congress, Wikimedia Commons or Europeana, and isn't another copy
    of the same disc (the Archive often holds several copies from different collections).
Roles come from the label text the Archive copied ("Tenor with piano", "Violin Solo; Piano accomp.", "under the direction of").
Writes sources/ia-selected.json in the same shape as sources/loc-selected.json.
"""
import json, re, hashlib, urllib.parse, collections
from music_names import load, fold, words, composer_of, opera_of, OPERA_COMPOSERS, earlier, cat, wd

items = load("sources/ia-78s.json", [])
media = load("sources/ia-media.json", {})
fixed = load("data/ia-titles.json", {})
earlier = earlier + load("sources/europeana-selected.json", [])

NOT_CLASSICAL = re.compile(r"(?i)fox ?trot|one[- ]step|two[- ]step|waltz song|dance orchestra|ragtime|hawaiian|vaudeville|comic|comedy|novelty|"
                           r"popular|minstrel|banjo|xylophone|marimba|accordion|ukulele|saxophone|whistl|yodel|monolog|recitation|talking|"
                           r"sacred|hymn|gospel|patriotic|national air|march\b|medley|selection|potpourri|ethnic|folk|band\b|jazz|dance\b")
CLASSICAL = re.compile(r"(?i)\bopera|classical|art song|lieder|aria\b|operetta")
VOICE = {"soprano": "soprano", "tenor": "tenor", "baritone": "baritone", "bass": "bass", "basso": "bass", "contralto": "contralto",
         "mezzo": "mezzo-soprano", "castrato": "castrato", "alto": "contralto"}
SOLO = {"violin": "violin", "violoncello": "cello", "cello": "cello", "piano": "piano", "pianoforte": "piano", "flute": "flute", "harp": "harp",
        "organ": "organ", "clarinet": "clarinet", "cornet": "cornet", "trumpet": "trumpet", "harpsichord": "harpsichord"}
ENSEMBLE = re.compile(r"(?i)orchest|symphony|philharmoni|band\b|quartet|quintet|trio\b|ensemble|chorus|choir|company|string|sinfoni|kapelle|concerts")

def nice(s):
    """'MATTIA BATTISTINI' -> 'Mattia Battistini'; 'ERNANI O DEI VERD'ANNI MIEI' -> "Ernani o dei verd'anni miei" (names stay as written otherwise)"""
    s = re.sub(r"\s+", " ", s).strip()
    if s.upper() != s or not re.search(r"[A-Z]", s): return s
    return re.sub(r"[^\W\d_]+(?:'[^\W\d_]+)?", lambda m: m.group(0).capitalize(), s.lower())
def nice_title(s):
    s = re.sub(r"\s+", " ", s).strip()
    if s.upper() != s: return s
    s = s.lower()
    return s[:1].upper() + s[1:]

# performer names: the hand-fixed spellings (data/ia-names.json), then the game's own spelling of the same name
# ("Fernando Delucia" = "Fernando De Lucia"), then Russian names run together with the patronymic
# ("Leonidvitalyevich Sobinov" -> "Leonid Sobinov")
NAME_FIX = load("data/ia-names.json", {})
KNOWN = {}
for r in cat:
    if r["id"].startswith("ia-"): continue    # not the Archive's own spellings from the last build
    for n in r.get("performers", []): KNOWN.setdefault(re.sub(r"[^a-z]", "", fold(n)), n)
for r in earlier:
    for n, _ in r["performers"]: KNOWN.setdefault(re.sub(r"[^a-z]", "", fold(n)), n)
FIRST = sorted("""Leonid Kyprian Nikolai Dmitri Vladimir Natalia Maria Evgeniya Evgenia Evgeni Lydia Vasili Vassili Oskar Nina Antonia Antonina Lev Ivan
Polikarp Kapiton Andrei Ioakhim Ioakim Maximilian Medea Sergei Vera Renee Alexander Aleksandr Mikhail Pavel Pyotr Gavriil Georgi Platon Konstantin
Anna Olga Elena Eugenia Ekaterina Fyodor Feodor Grigori Yakov Ilya Boris Alexei Anastasia Ekaterina Tatiana Xenia Zoya Valentina""".split(), key=len, reverse=True)
def near(a, b):
    if a == b: return True
    if len(a) < 8 or abs(len(a) - len(b)) > 1: return False
    if len(a) == len(b): return sum(x != y for x, y in zip(a, b)) == 1
    if len(a) > len(b): a, b = b, a
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))
lifespan = load("sources/ia-people.json", {})
SURNAME = collections.defaultdict(list)
for _n in set(KNOWN.values()) | {v["label"] for v in lifespan.values() if v and v.get("label")}:
    if len(_n.split()) >= 2 and not re.search(r"(?i)orch|band|quartet|chorus|company", _n):
        k = re.sub(r"[^a-z]", "", fold(_n.split()[-1]))
        if _n not in SURNAME[k]: SURNAME[k].append(_n)
TITLES = {"kammersanger", "kammersangerin", "hofopernsanger", "hofopernsangerin", "tenor", "bariton", "sopran", "orchestra", "orchester", "orch", "piano"}
def fix_name(n):
    out = fix_name_(n)
    if re.sub(r"[^a-z]", "", fold(out)) in TITLES: return ""
    # a hand-fixed spelling, or a name the game already spells this way, is kept as it is (not renamed to Wikidata's label)
    if n.strip() in NAME_FIX or out in NAME_FIX.values(): return out
    if out and re.sub(r"[^a-z]", "", fold(out)) in KNOWN: return KNOWN[re.sub(r"[^a-z]", "", fold(out))]
    # "Caruso" / "E. Caruso": the one performer the game knows by that surname
    w = out.split()
    if out and (len(w) == 1 or len(w) == 2 and re.match(r"^[A-Z][a-z]{0,3}\.$", w[0])):
        full = SURNAME.get(re.sub(r"[^a-z]", "", fold(w[-1])), [])
        full = [f for f in full if len(w) == 1 or fold(f)[0] == fold(w[0])[0]]
        if len(full) == 1: return full[0]
    # one person, one spelling: Wikidata's name for them ("Fedor Chaliapin" -> "Feodor Chaliapin"), or the game's own
    # spelling of that name; only when the surname still matches, so a wrong Wikidata match can't rename anyone
    info = lifespan.get(n) or lifespan.get(out)
    lab = (info or {}).get("label") or ""
    if lab and out and len(lab.split()) >= len(w) and near(re.sub(r"[^a-z]", "", fold(lab.split()[-1])), re.sub(r"[^a-z]", "", fold(out.split()[-1]))):
        return KNOWN.get(re.sub(r"[^a-z]", "", fold(lab)), lab)
    return out
def fix_name_(n):
    if n.strip() in NAME_FIX: return NAME_FIX[n.strip()]
    n = re.sub(r"(?<=[A-Za-z])\.(?=[A-Z])", ". ", re.sub(r"\.?cond\.?$|^\W+|\W+$", "", n.strip()))   # "C.Sabajno" -> "C. Sabajno"
    n = re.sub(r"(?i)^(?:Kapellm(?:eister)?\.?|Dir\.|Mo\.?|Maestro|Kgl\.?\s*(?:Operasang(?:er|erinde)|Kammers[äa]ng(?:er|erinde))?|(?:K\.\s*K\.\s*)?Hof(?:opern)?s[äa]nger(?:in)?|Kammers[äa]nger(?:in)?|Signor(?:a|ina)?|Mme\.?|Mlle\.?|Mr\.?|Mrs\.?|Miss)(?:\s+|(?<=\.))", "", nice(n)).strip().rstrip(".")
    if re.match(r"(?i)ork\.|orch\.? ledsag|orchestra accomp|piano accomp", n): return ""
    if re.match(r"(?i)solo |par |by ", n): return ""
    if n in NAME_FIX: return NAME_FIX[n]
    k = re.sub(r"[^a-z]", "", fold(n))
    if k in KNOWN: return KNOWN[k]
    w = n.split()
    if len(w) == 2 and len(w[0]) > 11 and re.search(r"(ovich|evich|ovna|evna|ichna|ov|ev)$", w[0].lower()):
        f = next((x for x in FIRST if w[0].lower().startswith(x.lower()) and len(w[0]) > len(x) + 4), None)
        if f:
            n = f + " " + w[1]
            return KNOWN.get(re.sub(r"[^a-z]", "", fold(n)), n)
    return n

def roles_for(performers, role_text, genre):
    rt, out = role_text.lower(), []
    voices = [v for k, v in VOICE.items() if re.search(r"\b" + k + r"\b", rt)]
    voice = voices[0] if len(voices) == 1 and not re.search(r"duet|duo|trio|quartet|sextet|ensemble", rt) else ("vocalist" if voices else None)
    solo = next((v for k, v in SOLO.items() if re.search(r"\b" + k + r"\s+solo", rt)), None)
    accomp = re.search(r"piano(?:forte)?\s+(?:accomp|by)|with piano|pianoforte by|accompanied", rt)
    conductor = re.search(r"under the direction|conducted|conductor|direttore|dirigent", rt)
    for i, n in enumerate(performers):
        if ENSEMBLE.search(n): out.append("orchestra" if not re.search(r"(?i)quartet|quintet|trio|chorus|choir", n) else "ensemble")
        elif i == 0: out.append(voice or solo or ("vocalist" if re.search(r"(?i)opera|song|lied|aria|arie|\bair\b|romance|chanson", genre) else "performer"))
        elif conductor and any(r in ("orchestra",) for r in out) and i == len(performers) - 1: out.append("conductor")
        elif accomp and out and out[0] != "piano": out.append("piano")
        elif re.search(r"\b(duet|duo|trio|quartet|sextet|with)\b", rt) and (voice or "vocalist" in out): out.append("vocalist")
        else: out.append("performer")
    return out

# composers whose sung records are almost all opera arias (with OPERA_COMPOSERS)
STAGE_TOO = set("Paladilhe Giordano Cilea Catalani Boito Ponchielli Mascagni Leoncavallo Halévy Reyer Lalo Thomas Massé Nicolai Lortzing Kienzl Goldmark Smetana Glinka Borodin Mussorgsky Rimsky-Korsakov Dargomyzhsky Serov Rubinstein Tchaikovsky Moniuszko Erkel Gomes Wolf-Ferrari Montemezzi Zandonai Charpentier Bruneau Leroux Saint-Saëns Humperdinck d'Albert Strauss Lehár Fall Kálmán Straus Messager Audran Planquette Lecocq Hervé Sullivan".split())
LIGHT = set("Herbert Lincke Sousa Friml Romberg Kern Berlin Ketèlbey Ketelbey Waldteufel Translateur Fucik Fučík Joplin Rosas Ivanovici Ziehrer".split())
POP = set("Cohan Gruber".split())    # popular songs and a Christmas carol: not what the game is about   # their orchestra records are dance and light music
def one_piece(title):
    return not re.search(r"(?i)^\s*\(?1[\.\)\-]|\b[12]\s*[\.\)-]\s*\w.*\b2\s*[\.\)-]|\s/\s|;\s*\(?2\)?\b", title)

firsts = collections.Counter(fold(fix_name(a["performers"][0])) for a in items if a["performers"])
later = collections.Counter(fold(fix_name(p)) for a in items for p in a["performers"][1:])
lifespan = load("sources/ia-people.json", {})
def plays(n):   # Wikidata calls them a conductor or a pianist
    return any(re.search(r"(?i)conductor|pianist|kapellmeister", ((v or {}).get("description") or "")) for k, v in lifespan.items() if fold(k) == n)
ACCOMP = {n for n, c in later.items() if firsts[n] == 0 and (c >= 8 or c >= 2 and plays(n))}
# dates: the Archive's year is right for most discs, but some are the year of a later pressing. A side is kept when its
# year fits the performer's life (Wikidata, sources/ia-people.json) and the years of their other records with a known
# date (the Library of Congress, Commons, Europeana, and the Archive's own sides dated to the day). An old opera upload
# dated only to the year, with nothing to check it against, is left out.
lifespan = load("sources/ia-people.json", {})
trusted = collections.defaultdict(list)
for r in earlier:
    if r["performers"]: trusted[fold(r["performers"][0][0])].append(r["year"])
for a in items:
    if a["performers"] and re.match(r"^\d{4}-\d\d-\d\d$", a["date"]) and not a["date"].endswith("-01-01"):
        trusted[fold(fix_name(a["performers"][0]))].append(int(a["date"][:4]))
def date_ok(it, name, y):
    precise = re.match(r"^\d{4}-\d\d-\d\d$", it["date"]) and not it["date"].endswith("-01-01")
    life = lifespan.get(it["performers"][0]) or lifespan.get(name)
    if life:
        if life.get("died") and y > life["died"]: return False
        if life.get("born") and y < life["born"] + 12: return False
    ys = trusted.get(fold(name), [])
    if len(ys) >= 2 and not precise and not min(ys) - 3 <= y <= max(ys) + 3: return False
    if not precise and "georgeblood" not in it.get("collections", []) and not life and len(ys) < 2: return False
    return True

out, why, seen = [], collections.Counter(), {}
def catno(c):
    m = re.search(r"\d{3,}", c or ""); return m.group() if m else ""
def core(t):
    """the title without translations, act numbers or quotes: 'Un di all azzurro spazio (Once O'er the Azure Fields)' -> 'Un di all azzurro spazio'"""
    return re.sub(r"\s*[\(\[][^)\]]*[\)\]]", " ", t).replace('"', " ")
loc_cat = {(fold(r["performers"][0][0]).split()[-1:][0] if r["performers"] else "", catno(r.get("catalog", ""))) for r in earlier if r.get("catalog")}
for it in items:
    m = media.get(it["id"])
    if m is None: why["MP3 not looked up yet"] += 1; continue
    if not m.get("file"): why["no MP3"] += 1; continue
    y = int(it["date"][:4]) if re.match(r"\d{4}", it["date"]) else None
    if not y or not 1895 <= y <= 1925: why["no year, or after 1925"] += 1; continue
    tech = (it.get("notes", "") + " " + it.get("genre", "")).lower()
    if y >= 1924 and ("acoustic" not in tech or "electric" in tech): why["1924-25 and not marked acoustic"] += 1; continue
    comps = it["composers"]
    if not comps: why["no classical composer"] += 1; continue
    blob = " ".join([it["genre"], it["roleText"], it["title"]] + it["performers"])
    if NOT_CLASSICAL.search(blob) and not CLASSICAL.search(it["genre"]) or re.search(r"(?i)selection|medley|pot-?pourri|fantasia on|gems from", it["title"]):
        why["popular, dance, sacred or band"] += 1; continue
    if fixed.get(it["id"]) == "": why["title couldn't be split into words"] += 1; continue
    title = fixed.get(it["id"]) or nice_title(it["title"])
    title = re.sub(r"\s*-?\s*\(?\bPt\.?\s*(\d)\s*(?:only)?\)?", r" (part \1)", title).strip()
    if title.count("(") > title.count(")"): title += ")"
    if re.search(r"[A-Za-z]{18,}", title): why["title needs fixing by hand (data/ia-titles.json)"] += 1; continue
    if re.search(r"[®Õ�]", title) or re.match(r"(?i)unspecified|untitled|unknown", title) or title == "": why["garbled or missing title"] += 1; continue
    if not one_piece(title): why["two pieces on one side"] += 1; continue
    # "Enrico Caruso and Metropolitan Opera Chorus" is two performers
    raw = [x for p in it["performers"] if p for x in re.split(r"(?i)\s+(?:and|&|with|und|et)\s+", p) if x.strip()]
    if any(p.count("-") >= 2 and " " not in p.strip() or p.count("-") >= 3 for p in raw): why["no performer named"] += 1; continue   # "Galli-Curci-Egener-Caruso-de Luca-Journet"
    performers = [fix_name(p) for p in raw]   # a composer playing or conducting his own music stays a performer
    performers = [p for p in performers if p and fold(p) not in ("none listed", "orchestra", "unknown")]
    if any(re.search(r"(?i)dance orch|jazz|marimba|novelty|\bband\b|light orch|salon|\bhis\b.*orch|'s\b.*orch|walzer$|waltz$", p) for p in performers): why["popular, dance, sacred or band"] += 1; continue
    if comps[0].split()[-1] in LIGHT and all(ENSEMBLE.search(p) for p in performers) or comps[0].split()[-1] in POP \
       or all(ENSEMBLE.search(p) for p in performers) and re.search(r"(?i)fantas|fantais", title):
        why["popular, dance, sacred or band"] += 1; continue
    if not performers: why["no performer named"] += 1; continue
    if not date_ok(it, performers[0], y): why["date doesn't fit the performer"] += 1; continue
    roles = roles_for(performers, it["roleText"], it["genre"] + " " + title)
    if roles[0] == "performer" and comp.split()[-1] in OPERA_COMPOSERS | STAGE_TOO and not re.search(r"(?i)violin|cello|piano|flute|cornet|orchestra|band|organ|harp", it["roleText"] + it["genre"]):
        roles[0] = "vocalist"     # a record of an opera composer with no instrument named is a singer's
    if "78-opera" in it.get("collections", []) and len(performers) > 1:
        # "Tenor Piano" / "Soprano Orchestra": the singer(s), then the pianist or the conductor. The last name is the
        # accompanist when the label says piano and there are two names, or when they never sing first anywhere
        piano = re.search(r"(?i)piano", it["roleText"])
        for i in range(1, len(performers)):
            last_one = i == len(performers) - 1
            if last_one and (fold(performers[i]) in ACCOMP or (piano and len(performers) == 2)): roles[i] = "piano" if piano else "conductor"
            else: roles[i] = "vocalist"
    # an orchestra record: the person named with the orchestra is its conductor (Toscanini with the La Scala Orchestra)
    if "orchestra" in roles and not re.search(r"(?i)soprano|tenor|baritone|bass|contralto|vocal|sung|song|duet|chorus|aria", it["roleText"]):
        roles = [r if r == "orchestra" else "conductor" for r in roles] if not any(r in VOICE.values() for r in roles) else roles
    # what Wikidata says they were, when the label doesn't say ("Jascha Heifetz" on a record with no description)
    for i, p in enumerate(performers):
        if roles[i] in ("performer", "vocalist", "conductor", "piano"):
            info = lifespan.get(p) or (lifespan.get(it["performers"][i]) if i < len(it["performers"]) else None)
            d = ((info or {}).get("description") or "").lower()
            r = next((v for k, v in [("violinist", "violin"), ("cellist", "cello"), ("pianist", "piano"), ("soprano", "soprano"), ("tenor", "tenor"),
                                     ("baritone", "baritone"), ("contralto", "contralto"), ("mezzo", "mezzo-soprano"), ("bass", "bass"), ("conductor", "conductor")] if k in d), None)
            if not r: continue
            if roles[i] in ("conductor", "piano") and r not in VOICE.values(): continue   # only a singer named as accompanist is corrected
            if not (roles[i] == "vocalist" and r in ("violin", "cello", "piano", "conductor") and i == 0): roles[i] = r
    comp = comps[0]
    # the opera, when the title names it ("Don Giovanni-Serenata", "Werther–Ah! non mi ridestar!", "Faust: Salut! demeure")
    opera, part = None, ""
    sm = re.match(r"^(.+?)\s*(?:[–:]|\s-\s|-(?=[A-Z]))\s*(.+)$", title)
    if sm and opera_of(comp, sm.group(1)): opera, part = opera_of(comp, sm.group(1)), sm.group(2).strip()
    voices = {"soprano", "tenor", "baritone", "bass", "contralto", "mezzo-soprano", "castrato", "vocalist"}
    if opera or re.search(r"(?i)\bopera\b", it["genre"]): genre = "Opera & stage"
    elif voices & set(roles):
        genre = "Opera & stage" if comp.split()[-1] in OPERA_COMPOSERS | STAGE_TOO else "Art songs"
    elif set(roles) <= {"piano"}: genre = "Piano music"
    elif "orchestra" in roles and not (set(roles) - {"orchestra", "conductor"}): genre = "Orchestral"
    else: genre = "Instrumental solos"
    label = (it.get("label") or "").strip()
    if label.isupper() and len(label) > 4: label = nice(label)
    lead = performers[0]
    # another copy of the same disc: same performer and matrix (or catalog number, or title) and year
    key = (fold(lead), re.sub(r"\W", "", fold(it.get("matrix") or "")) or catno(it.get("catalog")) or " ".join(sorted(words(core(title)))))
    key2 = (fold(lead), " ".join(sorted(words(core(part or title)))), y)     # the same take on a single- and a double-faced pressing
    if key not in seen and key2 in seen: key = key2
    if key in seen:
        if "restored" in m["file"].lower() and "restored" not in seen[key]["audio"].lower():   # keep the restored copy
            out.remove(seen[key])
        else: why["another copy of the same disc"] += 1; continue
    tw = words(core(part or title))
    last = fold(lead).split()[-1:]
    if (last[0] if last else "", catno(it.get("catalog"))) in loc_cat and catno(it.get("catalog")):
        why["already in the game"] += 1; continue
    if tw and any(any(last == fold(n).split()[-1:] for n, _ in r["performers"]) and (lambda lw: lw and len(tw & lw) * 3 >= 2 * min(len(tw), len(lw)))(words(core(r["title"])))
                  and abs(r["year"] - y) <= 2 for r in earlier):
        why["already in the game"] += 1; continue
    rec = {
        "id": "ia-" + hashlib.md5(it["id"].encode()).hexdigest()[:10],
        "audio": f"https://archive.org/download/{it['id']}/{urllib.parse.quote(m['file'])}",
        "performers": [[p, r] for p, r in zip(performers, roles)], "credits": [], "composers": comps,
        "title": (part if opera else title).strip().rstrip("."), "year": y, "yearMax": y, "date": it["date"][:10], "place": "",
        "label": label, "catalog": it.get("catalog") or "",
        "format": (label + " record") if label else "78 rpm record",
        "source": "https://archive.org/details/" + it["id"], "sourceName": "Internet Archive (Great 78 Project)" if "georgeblood" in it.get("collections", []) else "Internet Archive",
        "license": "Public domain in the US (recorded before 1926)",
        "genres": ["Opera"] if genre == "Opera & stage" else ["Classical music"], "genreHint": "Songs" if genre == "Art songs" else genre,
        "artSong": genre == "Art songs",
    }
    if m.get("seconds"): rec["seconds"] = m["seconds"]
    if opera: rec["opera"] = opera
    seen[key] = rec; seen[key2] = rec
    out.append(rec)
# one spelling per title: a title that matches, letter for letter (or with one letter different, for 8 letters or more),
# a title the game already has for that composer takes that title ("Omio Fernando" -> "O mio Fernando", "Card Nome" ->
# "Caro nome"); the Archive's own spellings of one title are made the same (the most common one wins)
def letters(t): return re.sub(r"[^a-z]", "", fold(core(t)))
known = collections.defaultdict(dict)
for r in earlier:
    if r.get("composers"): known[r["composers"][0]].setdefault(letters(r["title"]), r["title"])
for comp, v in wd.items():
    for w in (v or {}).get("works", []):
        kids = [c.get("label") if isinstance(c, dict) else c for c in (w.get("children") or [])]
        for nm in [w.get("label")] + w.get("alt", []) + kids:
            if nm: known[comp].setdefault(letters(nm), nm)
spell = collections.defaultdict(collections.Counter)
for r in out: spell[(r["composers"][0], letters(r["title"]))][r["title"]] += 1
# the Archive's spellings that differ by one letter ("Roide Ciel" and "Roi du ciel") are one title: the commoner one wins
by_comp = collections.defaultdict(list)
for (comp, k), v in spell.items(): by_comp[comp].append((sum(v.values()), k))
for comp, keys in by_comp.items():
    keys.sort(reverse=True)
    for i, (_, k) in enumerate(keys):
        tgt = next((k2 for _, k2 in keys[:i] if near(k, k2)), None)
        if tgt and tgt != k and (comp, k) in spell:
            spell[(comp, tgt)].update(spell.pop((comp, k)))
            for r in out:
                if r["composers"][0] == comp and letters(r["title"]) == k: r["_key"] = tgt
for r in out:
    k = r.pop("_key", None) or letters(r["title"])
    if len(k) < 5: continue
    kn = known.get(r["composers"][0], {})
    hit = kn.get(k) or next((t for kk, t in kn.items() if near(k, kk)), None)
    if hit: r["title"] = re.sub(r"\s*\([^)]*\)\s*$", "", hit).strip(); continue
    variants = spell[(r["composers"][0], k)]
    r["title"] = max(variants, key=lambda t: (variants[t], t.count(" "), sum(ord(c) > 127 for c in t)))
json.dump(out, open("sources/ia-selected.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(out), "Internet Archive recordings;", ", ".join(f"{v} {k}" for k, v in why.most_common()))
