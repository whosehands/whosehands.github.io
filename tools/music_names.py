"""Shared name rules for the record importers (select_europeana.py, select_ia.py).

composer_of("Verdi") / composer_of("Godard, Benjamin") -> the catalog's spelling of a classical composer, or None.
opera_of(composer, "Le Trouvère") -> the opera's usual name ("Il trovatore"), or None.
"""
import json, re, unicodedata, collections

def load(p, d):
    try: return json.load(open(p, encoding="utf-8"))
    except FileNotFoundError: return d
def fold(s): return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()
def words(s): return {w for w in re.findall(r"[a-z]+", fold(s)) if len(w) > 2}

cat = load("data/catalog.json", {"recordings": []})["recordings"]
wd = load("sources/wikidata-works.json", {})
earlier = load("sources/loc-selected.json", []) + load("sources/commons-selected.json", [])

# composers: the catalog's own spelling of each name, plus classical composers the catalog doesn't have yet
names = collections.Counter(r["composer"] for r in cat if r.get("composer") and r["composer"] != "Traditional")
for r in earlier: names.update(r["composers"][:1])
EXTRA = """Benjamin Godard|Fromental Halévy|Ernest Reyer|Émile Paladilhe|André Messager|Édouard Lalo|Léo Delibes|Adolphe Adam|
Daniel Auber|François-Adrien Boieldieu|Ferdinand Hérold|Aimé Maillart|Cécile Chaminade|Reynaldo Hahn|Gabriel Fauré|Henri Duparc|
Ernest Chausson|Charles-Marie Widor|Augusta Holmès|César Franck|Vincent d'Indy|Alfred Bruneau|Gustave Charpentier|Xavier Leroux|
Christoph Willibald Gluck|Jean-Baptiste Lully|Jean-Philippe Rameau|André Grétry|Étienne Méhul|Victor Massé|Louis Clapisson|
Jean Sibelius|Oskar Merikanto|Fredrik Pacius|Erkki Melartin|Armas Järnefelt|Robert Kajanus|Selim Palmgren|Toivo Kuula|Leevi Madetoja|
Edvard Grieg|Christian Sinding|Halfdan Kjerulf|Wilhelm Peterson-Berger|Wilhelm Stenhammar|August Söderman|Emil Sjögren|
Giulio Caccini|Francesco Paolo Tosti|Luigi Denza|Hans Hermann|Adolf Jensen|Carl Loewe|Peter Cornelius|Jacques Offenbach|Camille Saint-Saëns|
Jules Massenet|Ambroise Thomas|Giacomo Meyerbeer|Léo Delibes|Georges Bizet|Charles Gounod|Ruggero Leoncavallo""".replace("\n", "").split("|")
for n in EXTRA: names.setdefault(n.strip(), 0)
by_surname = collections.defaultdict(list)
for n, c in names.most_common():
    by_surname[fold(re.split(r"\s+", n)[-1])].append(n)
POPULAR = re.compile(r"(?i)songwriter|popular|vaudeville|music hall|chansonnier|cabaret|ragtime|lyricist|bandleader|film")
def classical(n):
    v = wd.get(n)
    if n in EXTRA: return True
    if not v: return False
    d = (v.get("description") or "").lower()
    return "composer" in d and not POPULAR.search(d) and (v.get("sitelinks") or 0) >= 20
def composer_of(raw):
    """'Godard, Benjamin' / 'Pacius, Fredrik (säv.)' / 'Verdi, Giuseppe' -> the catalog's name, if a classical composer"""
    raw = re.sub(r"\s*[(<].*?[)>]", "", raw).strip()
    if "," in raw: last, first = [x.strip() for x in raw.split(",", 1)]
    else: parts = raw.split(); last, first = (parts[-1] if parts else ""), " ".join(parts[:-1])
    for n in by_surname.get(fold(last.split()[-1] if last.split() else last), []):
        given = re.split(r"\s+", n)[0]
        if first and fold(first)[:1] != fold(given)[:1]: continue
        if classical(n): return n
    return None

# opera names, so "Le Trouvère ; Dieu que ma voix implore" is filed under Il trovatore (Wikidata knows the French names too)
STAGE = {}
for comp, v in wd.items():
    for w in (v or {}).get("works", []):
        if re.search(r"dramatico|opera|operetta|stage", " ".join(w.get("forms", [])).lower()):
            for nm in [w["label"]] + w.get("alt", []): STAGE.setdefault((comp, fold(nm)), w["label"])
OPERA = {fold(k): v for k, v in {   # for composers Wikidata's list doesn't cover yet
    "La Juive": "La Juive", "Paillasse": "Pagliacci", "Jocelyn": "Jocelyn", "Le Trouvère": "Il trovatore", "Le Barbier de Séville": "The Barber of Seville",
    "Guillaume Tell": "Guillaume Tell", "Sigurd": "Sigurd", "Le Chalet": "Le chalet", "Si j'étais roi": "Si j'étais roi", "Le Postillon de Lonjumeau": "Le postillon de Lonjumeau",
    "La Dame blanche": "La dame blanche", "Les Dragons de Villars": "Les dragons de Villars", "Le Coeur et la main": "Le cœur et la main",
    "Les Cloches de Corneville": "Les cloches de Corneville", "Lakmé": "Lakmé", "Le Roi d'Ys": "Le roi d'Ys", "Les Noces de Jeannette": "Les noces de Jeannette",
    "Le Pré aux clercs": "Le pré aux clercs", "Zampa": "Zampa", "Fra Diavolo": "Fra Diavolo", "Le Domino noir": "Le domino noir", "Galathée": "Galathée",
    "Paul et Virginie": "Paul et Virginie", "La Favorite": "La favorite", "Lucie de Lammermoor": "Lucia di Lammermoor", "Les Pêcheurs de perles": "Les pêcheurs de perles",
    "Ernani": "Ernani", "Se fossi re": "Si j'étais roi", "La Vie de bohème": "La bohème", "La Vie de bohême": "La bohème", "La Bohème": "La bohème",
    "Orphée": "Orfeo ed Euridice", "Orphée et Eurydice": "Orfeo ed Euridice", "Hänsel et Gretel": "Hänsel und Gretel", "La Walkyrie": "Die Walküre",
    "François les bas bleus": "François les bas-bleus", "Le Vaisseau fantôme": "The Flying Dutchman", "Les Noces de Figaro": "The Marriage of Figaro",
    "La Flûte enchantée": "The Magic Flute", "Les Contes d'Hoffmann": "The Tales of Hoffmann", "Le Freischütz": "Der Freischütz", "Sicilianska vespern": "Les vêpres siciliennes", "Rigoletto": "Rigoletto", "La Traviata": "La traviata", "Aïda": "Aida"}.items()}
OPERA_COMPOSERS = set("Verdi Puccini Donizetti Rossini Bellini Gounod Bizet Meyerbeer Massenet Wagner Thomas Halévy Leoncavallo Mascagni Ponchielli Delibes Offenbach Adam Auber Boieldieu Hérold Maillart Reyer Lalo Messager Godard Giordano Cilea Mozart Weber Flotow".split())
SONG_COMPOSERS = set("Tosti Denza Chaminade Hahn Fauré Duparc Chausson Holmès Schubert Schumann Brahms Wolf Grieg Sibelius".split())
def opera_of(comp, name):
    f = fold(name.strip())
    return OPERA.get(f) or STAGE.get((comp, f))   # the list above wins: it names each opera the way the rest of the game does

