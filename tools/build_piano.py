"""Build the game's piano (piano/*.mp3, piano/piano.json) from the lossless Salamander Grand Piano V3 (Alexander Holm, CC BY 3.0).

  git clone --depth 1 https://github.com/sfzinstruments/SalamanderGrandPiano ../salamander
  python3 tools/build_piano.py ../salamander/Samples      (needs numpy, scipy, soundfile, ffmpeg)

What it does to each of the 13 loudness layers x 30 sampled notes, always from the 48 kHz / 24-bit original:
  - starts every note at the same instant before its attack (the originals start 6-56 ms early, which smears chords);
  - measures the pitch and stores the correction to a smooth stretched tuning, worked out from the strings' own
    inharmonicity the way a tuner would (the originals are up to 60 cents sharp at the top);
  - evens out the voicing: a note much louder, duller or further left or right than its neighbours is brought most of
    the way towards them, with a gentle minimum-phase filter (no pre-echo);
  - keeps the whole natural decay, and encodes as the best variable-bit-rate MP3, plus a 3.6-second copy (...s.mp3)
    for the many notes that are damped sooner.
It also makes the two impulse responses the engine uses: hall.flac (a small concert hall) and strings.flac (all the
undamped strings ringing in sympathy while the pedal is down), and copies the release and pedal sounds.
piano.json holds the tuning, the loudness of every note at every layer, and each file's gain.
"""
import sys, os, json, subprocess, tempfile
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt, lfilter, oaconvolve
from scipy.ndimage import gaussian_filter1d
from multiprocessing import Pool

SRC = sys.argv[1] if len(sys.argv) > 1 else "../salamander/Samples"
OUT = "piano"; SR = 48000; LAY = list(range(1, 17)); SHIP = list(range(2, 15)); NI = 30
NAMES = ["A", "C", "D#", "F#"]; OUTN = ["A", "C", "Ds", "Fs"]
midi = lambda i: 21 + 3 * i
src = lambda i: NAMES[i % 4] + str(midi(i) // 12 - 1)
dst = lambda i: OUTN[i % 4] + str(midi(i) // 12 - 1)
hz = lambda m, c=0: 440 * 2 ** ((m - 69 + c / 100) / 12)
SHORT = 3.6; PRE = 0.004                                   # seconds kept before the attack
BANDS = 2 ** np.arange(np.log2(27.5), np.log2(17000), 0.5)

def kweight(x):
    x = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], x, axis=0)
    return lfilter([1, -2, 1], [1, -1.99004745483398, 0.99007225036621], x, axis=0)
def onset(mono, m):
    y = np.abs(sosfilt(butter(2, max(150, 1.5 * hz(m) if m > 60 else 150), "high", fs=SR, output="sos"), mono))
    e = np.sqrt(np.convolve(y ** 2, np.ones(48) / 48, "same")); pk = e[:int(.3 * SR)].max()
    j = int(np.argmax(e > pk * .25))
    while j > 0 and e[j] > pk * .05: j -= 1
    return j
def pitch(x, m):
    """cents from equal temperament, and inharmonicity B, fitted to the partials f_n = n f1 sqrt(1 + B n^2)"""
    f = hz(m); seg = x[int(.12 * SR):int(.12 * SR) + int(min(3, len(x) / SR - .3) * SR)]; n = 1 << 18
    X = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), n)); fr = SR / n; pk = []; B = 0; A = None
    for k in range(1, max(1, int(min(16 if m <= 40 else 12, 9000 / f))) + 1):
        c = k * f * np.sqrt(1 + B * k * k); lo, hi = int(c * 2 ** (-45 / 1200) / fr), int(c * 2 ** (75 / 1200) / fr) + 2
        j = lo + int(np.argmax(X[lo:hi])); a, b, d = np.log(X[j - 1:j + 2] + 1e-12)
        pk.append((k, (j + .5 * (a - d) / (a - 2 * b + d + 1e-12)) * fr, X[j]))
        if len(pk) >= 3:
            K, F, W = map(np.array, zip(*pk)); W = np.sqrt(W); A = np.polyfit(K ** 2, (F / K) ** 2, 1, w=W / W.max() + .05); B = float(np.clip(A[0] / A[1], 0, .03))
    f1 = np.sqrt(A[1] * (1 + B)) if A is not None else pk[0][1]
    return float(1200 * np.log2(f1 / f)), B
def bands(x):
    n = SR; P = (np.abs(np.fft.rfft(x[:n] * np.hanning(2 * n)[n:, None], n, axis=0)) ** 2).sum(1); fq = np.fft.rfftfreq(n, 1 / SR)
    return [float(10 * np.log10(P[(fq >= b * 2 ** -.25) & (fq < b * 2 ** .25)].sum() + 1e-12)) for b in BANDS]
def measure(a):
    i, v = a; x, _ = sf.read(f"{SRC}/{src(i)}v{v}.flac"); on = onset(x.mean(1), midi(i)); y = x[on:]
    y = np.vstack([y, np.zeros((max(0, SR - len(y)), 2))])
    p = (kweight(y[:int(.4 * SR)]) ** 2).sum(1).mean(); c, B = pitch(y.mean(1), midi(i))
    return dict(on=on, loud=10 * np.log10(p), lr=10 * np.log10((y[:SR, 0] ** 2).mean() / (y[:SR, 1] ** 2).mean()), cents=c, B=B, bands=bands(y))

def robust_smooth(y, sig):
    """smooth along notes, ignoring outliers"""
    y = np.asarray(y, float); w = np.ones_like(y)
    for _ in range(6):
        s = gaussian_filter1d(y * w, sig, mode="nearest") / gaussian_filter1d(w, sig, mode="nearest"); r = np.abs(y - s); w = 1 / (1 + (r / (1.5 * np.median(r) + 1e-6)) ** 2)
    return s
def stretch(B):
    """the tuning curve (cents, notes 21-108): octaves matched on the partials a tuner listens to, A4 = 440"""
    m = np.arange(21, 109); t = (m - 64.5) / 43.5; V = np.vander(t, 8); rows, rhs = [], []
    p = lambda k, b: 1200 * np.log2(k * np.sqrt((1 + b * k * k) / (1 + b)))
    for a in range(0, 76):
        for (hi, lo), w in (((2, 1), np.interp(m[a], [21, 60, 84], [0, .4, 1])), ((4, 2), 1.0), ((6, 3), np.interp(m[a], [21, 50, 66], [1.4, .8, 0]))):
            # partial `hi` of the low note against partial `lo` of the note an octave up
            rows.append(w * (V[a + 12] - V[a])); rhs.append(w * (p(hi, B[a]) - p(lo, B[a + 12]) - 1200))
    rows.append(50 * V[48]); rhs.append(0)
    return V @ np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=None)[0]
def minphase(db, f, n=4096):
    """minimum-phase FIR with gain `db` at frequencies `f`"""
    fq = np.fft.rfftfreq(n, 1 / SR); H = np.interp(np.log(np.maximum(fq, 5)), np.log(f), db) / 20 * np.log(10)
    c = np.fft.irfft(H, n); w = np.zeros(n); w[0] = w[n // 2] = 1; w[1:n // 2] = 2
    return np.fft.irfft(np.exp(np.fft.rfft(c * w)), n)[:n // 2]
def encode(x, path, q="0"):
    with tempfile.NamedTemporaryFile(suffix=".wav") as t:
        sf.write(t.name, x, SR, subtype="FLOAT")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", t.name, "-c:a", "libmp3lame", "-q:a", q, "-joint_stereo", "1", "-map_metadata", "-1", "-id3v2_version", "0", path], check=True)
def make(a):
    i, v, on, eq, bal = a; x, _ = sf.read(f"{SRC}/{src(i)}v{v}.flac"); s = max(0, on - int(PRE * SR)); x = x[s:]
    x = sosfilt(butter(2, min(24, .8 * hz(midi(i))), "high", fs=SR, output="sos"), x, axis=0)
    h = minphase(np.array(eq), BANDS); x = np.stack([oaconvolve(x[:, c], h)[:len(x)] for c in (0, 1)], 1)
    x[:, 0] *= 10 ** (bal / 40); x[:, 1] *= 10 ** (-bal / 40)
    n = int(.002 * SR); x[:n] *= np.linspace(0, 1, n)[:, None]
    # the end: where it has died away 66 dB below its loudest, or the end of the original; a long smooth fade either way
    e = np.sqrt((x ** 2).sum(1)[:len(x) // 4800 * 4800].reshape(-1, 4800).mean(1)); top = e.max(); alive = np.nonzero(e > top * 10 ** (-66 / 20))[0]
    end = min(len(x), (alive[-1] + 2) * 4800); x = x[:end]; f = min(int(1.5 * SR), end // 3); x[-f:] *= (np.cos(np.linspace(0, np.pi, f)) * .5 + .5)[:, None]
    p = 10 * np.log10((kweight(x[int(PRE * SR):int((PRE + .4) * SR)]) ** 2).sum(1).mean()); g = .8 / np.abs(x).max()
    encode(x * g, f"{OUT}/{dst(i)}v{v}.mp3", Q)
    # most notes are damped long before they die away: a short copy (ending in a quick fade) saves players the rest
    if len(x) > (SHORT + .8) * SR:
        y = x[:int(SHORT * SR)].copy(); f = int(.2 * SR); y[-f:] *= np.linspace(1, 0, f)[:, None]; encode(y * g, f"{OUT}/{dst(i)}v{v}s.mp3", Q)
    return i, v, p + 20 * np.log10(g), len(x) / SR
Q = os.environ.get("MP3Q", "0")

def hall():
    """a small concert hall (22 x 15 x 10 m), heard from the first rows: 1st-3rd order reflections off its walls, then a dense
    tail that dies away sooner in the treble, as air and seats make it do"""
    rng = np.random.default_rng(3); n = int(2.1 * SR); ir = np.zeros((n, 2)); R = np.array([22., 15., 10.]); S = np.array([5., 7.9, 1.6]); L = np.array([11.5, 7.1, 2.1])
    fq = lambda N: np.fft.rfftfreq(N, 1 / SR); d0 = np.linalg.norm(S - L)
    early = np.zeros((n, 2))
    for a in np.ndindex(5, 5, 5):
        k = np.array(a) - 2; img = np.where(k % 2 == 0, S, R - S) + k * R; o = np.abs(k).sum()
        if o == 0 or o > 3: continue
        d = img - L; r = np.linalg.norm(d); t = (r - d0) / 343 + .004; g = d0 / r * .80 ** o; j = int(t * SR)
        if j + 400 > n: continue
        az = d[1] / r; N = 512; mag = 1 / np.sqrt(1 + (fq(N) / (7000 / o)) ** 2); h = np.fft.irfft(mag, N); h = np.roll(h, 40)[:200] * np.hanning(400)[200:] ** .5
        lag = int(abs(az) * .0006 * SR)
        for c, s in ((0, 1), (1, -1)):
            q = j + (lag if s * az < 0 else 0); early[q:q + 200, c] += g * (1 + .45 * s * az) * h * (1 if (k.sum() % 2 == 0) else .9)
    t = np.arange(n) / SR; edges = [0, 125, 250, 500, 1000, 2000, 4000, 8000, 24000]; rt = [1.9, 1.85, 1.75, 1.7, 1.6, 1.35, 1.0, .6]
    N = rng.standard_normal((n, 2)); F = np.fft.rfft(N, axis=0); f = np.fft.rfftfreq(n, 1 / SR); tail = np.zeros((n, 2)); mono = np.fft.rfft(rng.standard_normal(n))
    for b in range(8):
        lo, hi = edges[b], edges[b + 1]; w = np.clip(np.interp(np.log2(np.maximum(f, 1)), np.log2(np.maximum([lo / 1.2 + 1e-3, lo * 1.2 + 1e-3, hi / 1.2, hi * 1.2], 1e-3)), [0, 1, 1, 0]), 0, 1) if b else (f < hi) * 1.
        coh = [.75, .6, .4, .2, .1, 0, 0, 0][b]                    # low notes are nearly mono in a real room
        for c in (0, 1): tail[:, c] += np.fft.irfft((F[:, c] * np.sqrt(1 - coh ** 2) + mono * coh) * w, n) * 10 ** (-3 * t / rt[b])
    tail *= (1 - np.exp(-np.maximum(0, t - .012) / .035))[:, None]
    early /= np.sqrt((early ** 2).sum() / 2); tail /= np.sqrt((tail ** 2).sum() / 2); ir = early * .62 + tail
    f = int(.4 * SR); ir[-f:] *= (np.cos(np.linspace(0, np.pi, f)) * .5 + .5)[:, None]; return ir / np.sqrt((ir ** 2).sum() / 2)
def strings(tun, B):
    """what the undamped strings give back when the pedal is down: every partial of every string, each ringing at its own
    pitch and dying at its own rate. A played note wakes the strings that share partials with it."""
    rng = np.random.default_rng(5); T = 3.0; n = int(T * SR); t = np.arange(n) / SR; ir = np.zeros((n, 2))
    for m in range(21, 109):
        f1 = hz(m, tun[m - 21]); b = B[m - 21]
        for k in range(1, 25):
            f = k * f1 * np.sqrt((1 + b * k * k) / (1 + b))
            if f > 7000: break
            t60 = np.clip(14 * (110 / f) ** .55, .5, 16) * (1.0 if m < 89 else .7); a = k ** -.7 * (f / 300) ** -.25; pan = np.clip((m - 64) / 60 + rng.normal(0, .25), -.8, .8); ph = rng.uniform(0, 2 * np.pi, 2)
            L = min(n, int(t60 * SR)); e = a * 10 ** (-3 * t[:L] / t60)
            ir[:L, 0] += e * np.sqrt(.5 - pan / 2) * np.sin(2 * np.pi * f * t[:L] + ph[0]); ir[:L, 1] += e * np.sqrt(.5 + pan / 2) * np.sin(2 * np.pi * f * t[:L] + ph[0] + .6 * (ph[1] - np.pi) / np.pi)
    ir *= (1 - np.exp(-t / .012))[:, None]; f = int(1.2 * SR); ir[-f:] *= (np.cos(np.linspace(0, np.pi, f)) * .5 + .5)[:, None]
    return ir / np.sqrt((ir ** 2).sum() / 2)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    keys = [(i, v) for i in range(NI) for v in LAY]
    with Pool() as pool: M = dict(zip(keys, pool.map(measure, keys, chunksize=8)))
    G = lambda k: np.array([[M[i, v][k] for v in LAY] for i in range(NI)])
    # tuning
    cents = np.median(G("cents")[:, 3:], 1); Bi = np.median(G("B")[:, 3:], 1); mi = np.array([midi(i) for i in range(NI)]); ok = Bi > 1e-5
    good = ok & (mi < 97); lb = np.polyfit(mi[good & (mi < 45)], np.log(Bi[good & (mi < 45)]), 1), np.polyfit(mi[good & (mi >= 45)], np.log(Bi[good & (mi >= 45)]), 1)
    m = np.arange(21, 109); B = np.exp(np.logaddexp(*(np.polyval(p, m) for p in lb))); tun = stretch(B)
    # loudness surface: smooth across notes, rising across layers
    loud = G("loud"); S = np.stack([robust_smooth(loud[:, j], 3.0) for j in range(16)], 1); S = gaussian_filter1d(S, .7, axis=1, mode="nearest")
    for j in range(1, 16): S[:, j] = np.maximum(S[:, j], S[:, j - 1] + .3)
    # voicing: each half-octave band against the same band in the neighbouring notes
    E = np.array([[M[i, v]["bands"] for v in LAY] for i in range(NI)]); EQ = np.zeros_like(E)
    for j in range(16):
        for b in range(len(BANDS)):
            d = robust_smooth(E[:, j, b], 2.2) - E[:, j, b]; EQ[:, j, b] = d
    rel = E - E.max(2, keepdims=True); fb = BANDS[None, None, :] / np.array([hz(q) for q in mi])[:, None, None]
    EQ = gaussian_filter1d(EQ, .8, axis=1, mode="nearest") * .65 * np.clip((rel + 60) / 25, 0, 1) * np.clip((fb - .5) / .2, 0, 1); EQ = np.clip(gaussian_filter1d(EQ, .6, axis=2, mode="nearest"), -6, 5)
    lr = np.median(G("lr"), 1); bal = np.clip(.75 * (np.clip(gaussian_filter1d(lr, 5, mode="nearest"), -3, 3) - lr), -9, 9)
    on = G("on"); print("attack position, ms: %.0f to %.0f" % (on.min() / 48, on.max() / 48)); np.set_printoptions(precision=1, suppress=True, linewidth=180)
    print("measured cents", cents); print("target cents  ", tun[mi - 21]); print("balance fix dB", bal); print("eq rms dB", np.sqrt((EQ ** 2).mean((1, 2)))); print("loudness fix dB, layer 9:", S[:, 8] - loud[:, 8])
    jobs = [(i, v, int(on[i, v - 1]), EQ[i, v - 1].tolist(), float(bal[i])) for i in range(NI) for v in SHIP]
    for f in os.listdir(OUT):
        if f.endswith(".mp3"): os.remove(f"{OUT}/{f}")
    with Pool() as pool: res = pool.map(make, jobs, chunksize=6)
    lev = np.zeros((NI, len(SHIP))); dur = np.zeros_like(lev)
    for i, v, p, d in res: lev[i, v - SHIP[0]] = p; dur[i, v - SHIP[0]] = d
    # the small sounds: damper noise (one per key), string resonance on release, pedal
    small = {}
    for k in range(1, 89): small[f"rel{k}"] = (f"rel{k}", 1.0)
    for i in range(23):
        for t in ("S", "L"): small[f"harm{t}{dst(i)}"] = (f"harm{t}{src(i)}", 6.0)
    for p in ("pedalD1", "pedalD2", "pedalU1", "pedalU2"): small[p] = (p, 5.0)
    gains = {}
    for name, (s, mx) in small.items():
        x, _ = sf.read(f"{SRC}/{s}.flac"); x = x[:int(mx * SR)]; f = min(len(x) // 3, int(.3 * SR)); x[-f:] *= np.linspace(1, 0, f)[:, None]; g = .7 / np.abs(x).max(); gains[name] = round(1 / g, 6); encode(x * g, f"{OUT}/{name}.mp3", "2")
    for name, ir in (("hall", hall()), ("strings", strings(tun, B))):
        g = .9 / np.abs(ir).max(); sf.write(f"{OUT}/{name}.flac", ir * g, SR, subtype="PCM_16"); gains[name] = round(float(1 / g), 6)
    json.dump({"about": "Built by tools/build_piano.py from Salamander Grand Piano V3 (Alexander Holm, CC BY 3.0)", "layers": SHIP, "pre": PRE, "short": SHORT,
               "measured": [round(float(c), 2) for c in cents], "tuning": [round(float(c), 2) for c in tun],
               "loud": [[round(float(x), 2) for x in r] for r in S], "level": [[round(float(x), 2) for x in r] for r in lev], "dur": [[round(float(x), 2) for x in r] for r in dur],
               "small": gains}, open(f"{OUT}/piano.json", "w"), separators=(",", ":"))
    tot = sum(os.path.getsize(f"{OUT}/{f}") for f in os.listdir(OUT)); print("%d files, %.0f MB" % (len(os.listdir(OUT)), tot / 1e6))
