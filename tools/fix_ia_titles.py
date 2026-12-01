"""Split the run-together titles of the Internet Archive's older opera uploads ("Voichesapete" -> "Voi che sapete").

Those items (its "78-opera" collection: Melba, Plançon, Battistini, Moreschi, the Russian singers...) were catalogued
without spaces. A title that matches, letter for letter, an aria or song already known to the game (from the other
records and from Wikidata) takes that title; anything else is split into the likeliest words of Italian, French, German
or English (by word frequency, with apostrophes kept as elisions: "Bellafigliadell' amore" -> "Bella figlia dell'amore").
Writes data/ia-titles.json {item id: title}. A title fixed by hand in that file is kept.
Needs the wordfreq package (pip install wordfreq); run by hand after a new Internet Archive listing:
  python3 tools/fix_ia_titles.py
"""
import json, re, math, unicodedata, sys
from wordfreq import top_n_list, word_frequency
def fold(s): return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()
DICT = {}
def dic(lang):
    if lang not in DICT:
        d = {}
        for w in top_n_list(lang, 300000):
            if w.isalpha():
                f = fold(w)
                if f not in d: d[f] = (w, word_frequency(w, lang))
        DICT[lang] = d
    return DICT[lang]
ELIDE = {"fr": {"l", "d", "qu", "m", "s", "t", "n", "j", "c", "jusqu", "lorsqu", "puisqu"}, "it": {"l", "d", "dell", "un", "quell", "bell", "m", "t", "s", "c", "nell", "all", "sull", "dall", "v", "quest", "com", "tutt", "anch", "ch", "dov", "cos"}}
def seg(s, lang, marks=frozenset()):
    """best split of s (letters only); a word must end at each apostrophe position in marks, ideally an elided word (l', qu', dell')"""
    d = dic(lang); el = ELIDE.get(lang, set()); n = len(s); best = [(0.0, [])] + [(1e18, None)] * n
    for i in range(1, n + 1):
        for j in range(max(0, i - 24), i):
            if best[j][1] is None or any(j < p < i for p in marks): continue
            w = s[j:i]
            if i in marks:
                form, cost = (w + "'", 1.0) if w in el else (w + "'", 30.0)
            elif w in d:
                form, f = d[w]
                cost = -math.log(f) + (3 if len(w) == 1 and w not in "aeoiy" else 0)
            else: form, cost = w, 16 + 4 * len(w)
            c = best[j][0] + cost
            if c < best[i][0]: best[i] = (c, best[j][1] + [form])
    return best[n]
def split_tok(tok, lang):
    letters, marks = "", set()
    for ch in tok:
        if ch == "'": marks.add(len(letters))
        elif not ch.isspace(): letters += ch
    c, ws = seg(fold(letters), lang, frozenset(marks))
    return ws, c
def split_title(t, langs=("it", "fr", "de", "en")):
    t = re.sub(r"\s*-?\s*\(?\bPt\.?\s*(\d)\s*(?:only)?\)?", r" (part \1)", t)   # "Nonmidir-Pt1" -> "Nonmidir (part 1)"
    chunks = re.findall(r"[A-Za-zÀ-ÿ]+(?:'\s*[A-Za-zÀ-ÿ]+)*|[^A-Za-zÀ-ÿ]+", t)
    def needs(ch):
        letters = re.sub(r"[^A-Za-zÀ-ÿ]", "", ch)
        if len(letters) < 5 and not re.match(r"^[OAE][A-Z]", ch): return False
        return not any(fold(letters) in dic(l) for l in langs) or re.match(r"^[OAE][A-Z]", ch)
    best = None
    for lang in langs:
        out, total, known = [], 0, 0
        for ch in chunks:
            if re.match(r"[A-Za-zÀ-ÿ]", ch) and ch.lower() != "part" and needs(ch):
                lead = ""
                if re.match(r"^[OAE][A-Z]", ch): lead, ch = ch[0] + " ", ch[1:]          # "ODio" -> "O Dio"
                ws, c = split_tok(ch, lang); total += c
                if lead: ws = [lead.strip()] + ws
                if ch[0].isupper() and ws: ws[0] = ws[0][:1].upper() + ws[0][1:]
                out.append(" ".join(ws).replace("' ", "'"))
                if lead and len(ws) > 1: out[-1] = ws[0] + " " + ws[1][:1].upper() + " ".join(ws[1:])[1:]
            else:
                out.append(ch)
                if re.match(r"[A-Za-zÀ-ÿ]", ch): total += -math.log(dic(lang)[fold(ch)][1]) if fold(ch) in dic(lang) else 16 + 4 * len(ch)
        if best is None or total < best[0]: best = (total, lang, out)
    s = re.sub(r"\s+", " ", "".join(best[2])).replace(" ,", ",").strip()
    return s[:1].upper() + s[1:], best[1]

SHORT = set("""e o a i il la le lo li gli di da de du del in un mi ti si ma ah oh se ne et en au je tu ce ci al ed io am an zu im er es
the of my to me we he no do so on at by is it be as or up us mon ta sa ô d l t m s j qu c n v un dell all sull nell quell bell com ch cos dov
anch tutt quest è à ò ù né sì là te ai ou ge if wo ab um ob ja ei ha nu già può più ciò su tu va vo fa sa re ho hai""".split())
if __name__ == "__main__":
    def load(p, d):
        try: return json.load(open(p, encoding="utf-8"))
        except FileNotFoundError: return d
    items = [a for a in load("sources/ia-78s.json", []) if "78-opera" in a.get("collections", []) or re.search(r"[A-Za-z]{18,}", a["title"])]
    fixed = load("data/ia-titles.json", {})
    # every title the game already knows, by its letters alone
    known = {}
    def add(t):
        t = re.sub(r"\s*\([^)]*\)\s*$", "", t or "").strip()
        k = re.sub(r"[^a-z]", "", fold(t))
        if len(k) >= 6: known.setdefault(k, t)
    for r in load("data/catalog.json", {"recordings": []})["recordings"]:
        if not r["id"].startswith("ia-"):   # not the Archive's own titles, or a bad split would confirm itself
            add(r.get("title")); add(r.get("movement"))
    for f in ["sources/loc-selected.json", "sources/commons-selected.json", "sources/europeana-selected.json"]:
        for r in load(f, []): add(r.get("title"))
    for comp, v in load("sources/wikidata-works.json", {}).items():
        for w in (v or {}).get("works", []):
            for nm in [w.get("label")] + w.get("alt", []): add(nm)
            for c in w.get("children", []) or []: add(c.get("label") if isinstance(c, dict) else c)
    n_known = n_split = 0
    for a in items:
        if a["id"] in fixed: continue
        t = a["title"]
        chunks = re.findall(r"[A-Za-zÀ-ÿ]+(?:'\s*[A-Za-zÀ-ÿ]+)*", re.sub(r"Pt\.?\s*\d", "", t))
        if not any(re.match(r"^[OAE][A-Z]", c) or (len(re.sub(r"[^A-Za-zÀ-ÿ]", "", c)) >= 5 and not any(fold(re.sub(r"[^A-Za-zÀ-ÿ]", "", c)) in dic(l) for l in ("it", "fr", "de", "en")))
                   or "' " in c for c in chunks):
            continue     # already written with spaces: keep it as it is
        base = re.sub(r"\s*-?\s*\(?\bPt\.?\s*(\d)\s*(?:only)?\)?", "", t)
        k = re.sub(r"[^a-z]", "", fold(base))
        if k in known:
            part = re.search(r"Pt\.?\s*(\d)", t)
            fixed[a["id"]] = known[k] + (f" (part {part.group(1)})" if part else ""); n_known += 1
        else:
            v = split_title(t)[0]
            # a split with leftover fragments ("wo eil st du hin", "Air de Ry so or") is worse than no record: "" leaves it out
            toks = [x.lower().rstrip("'") for x in re.findall(r"[^\W\d_]+'?", v)]
            odd = [x for x in toks if len(x) <= 2 and x not in SHORT]
            unknown = [x for x in toks if len(x) > 2 and not any(fold(x) in dic(l) for l in ("it", "fr", "de", "en"))]
            fixed[a["id"]] = "" if odd or len(unknown) >= 2 or any(len(x) <= 4 for x in unknown) else v; n_split += 1
    json.dump(fixed, open("data/ia-titles.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)
    print(n_known, "titles matched a known title,", n_split, "split into words;", len(fixed), "in data/ia-titles.json")
