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
from music_names import load, fold, words, composer_of, opera_of, OPERA_COMPOSERS, earlier, cat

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
    return re.sub(r"[A-Za-zÀ-ÿ]+(?:'[a-zà-ÿ]+)?", lambda m: m.group(0).capitalize(), s.lower())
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
    for n in r.get("performers", []): KNOWN.setdefault(re.sub(r"[^a-z]", "", fold(n)), n)
for r in earlier:
    for n, _ in r["performers"]: KNOWN.setdefault(re.sub(r"[^a-z]", "", fold(n)), n)
FIRST = sorted("""Leonid Kyprian Nikolai Dmitri Vladimir Natalia Maria Evgeniya Evgenia Evgeni Lydia Vasili Vassili Oskar Nina Antonia Antonina Lev Ivan
Polikarp Kapiton Andrei Ioakhim Ioakim Maximilian Medea Sergei Vera Renee Alexander Aleksandr Mikhail Pavel Pyotr Gavriil Georgi Platon Konstantin
Anna Olga Elena Eugenia Ekaterina Fyodor Feodor Grigori Yakov Ilya Boris Alexei Anastasia Ekaterina Tatiana Xenia Zoya Valentina""".split(), key=len, reverse=True)
def fix_name(n):
    n = re.sub(r"^(?:Kapellm(?:eister)?\.?|Dir\.|Mo\.?|Maestro|Kgl\.?\s*Operasang(?:er|erinde)|(?:K\.\s*K\.\s*)?Hof(?:opern)?s[äa]nger(?:in)?|Kammers[äa]nger(?:in)?|Signor(?:a|ina)?|Mme\.?|Mlle\.?|Mr\.?|Mrs\.?|Miss)\s+", "", nice(n)).strip().rstrip(".")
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
LIGHT = set("Herbert Lincke Sousa Friml Romberg Kern Berlin Ketèlbey Ketelbey Waldteufel Translateur Fucik Fučík Joplin".split())   # their orchestra records are dance and light music
def one_piece(title):
    return not re.search(r"(?i)^\s*\(?1[\.\)\-]|\b[12]\s*[\.\)-]\s*\w.*\b2\s*[\.\)-]|\s/\s|;\s*\(?2\)?\b", title)

firsts = collections.Counter(fold(fix_name(a["performers"][0])) for a in items if a["performers"])
later = collections.Counter(fold(fix_name(p)) for a in items for p in a["performers"][1:])
ACCOMP = {n for n, c in later.items() if c >= 3 and firsts[n] == 0}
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
    if NOT_CLASSICAL.search(blob) and not CLASSICAL.search(it["genre"]): why["popular, dance, sacred or band"] += 1; continue
    title = fixed.get(it["id"]) or nice_title(it["title"])
    title = re.sub(r"\s*-?\s*\(?\bPt\.?\s*(\d)\s*(?:only)?\)?", r" (part \1)", title).strip()
    if re.search(r"[A-Za-z]{18,}", title): why["title needs fixing by hand (data/ia-titles.json)"] += 1; continue
    if re.search(r"[®Õ�]", title): why["garbled title"] += 1; continue
    if not one_piece(title): why["two pieces on one side"] += 1; continue
    # "Enrico Caruso and Metropolitan Opera Chorus" is two performers
    raw = [x for p in it["performers"] if p for x in re.split(r"\s+(?:and|&|with|und|et)\s+", p) if x.strip()]
    performers = [fix_name(p) for p in raw]   # a composer playing or conducting his own music stays a performer
    performers = [p for p in performers if p and fold(p) not in ("none listed", "orchestra", "unknown")]
    if any(re.search(r"(?i)dance orch|jazz|marimba|novelty|\bband\b", p) for p in performers): why["popular, dance, sacred or band"] += 1; continue
    if comps[0].split()[-1] in LIGHT and all(ENSEMBLE.search(p) for p in performers): why["popular, dance, sacred or band"] += 1; continue
    if not performers: why["no performer named"] += 1; continue
    if not date_ok(it, performers[0], y): why["date doesn't fit the performer"] += 1; continue
    roles = roles_for(performers, it["roleText"], it["genre"] + " " + title)
    if roles[0] == "performer" and comp.split()[-1] in OPERA_COMPOSERS | STAGE_TOO and not re.search(r"(?i)violin|cello|piano|flute|cornet|orchestra|band|organ|harp", it["roleText"] + it["genre"]):
        roles[0] = "vocalist"     # a record of an opera composer with no instrument named is a singer's
    if "78-opera" in it.get("collections", []) and len(performers) > 1:
        # "Tenor Piano" / "Soprano Orchestra": the singer(s), then the pianist or the conductor (who never sings first anywhere)
        for i in range(1, len(performers)):
            if fold(performers[i]) in ACCOMP: roles[i] = "piano" if re.search(r"(?i)piano", it["roleText"]) else "conductor"
            else: roles[i] = "vocalist"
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
json.dump(out, open("sources/ia-selected.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(out), "Internet Archive recordings;", ", ".join(f"{v} {k}" for k, v in why.most_common()))
