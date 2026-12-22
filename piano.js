/* Whose Hands piano: plays piano-roll notes on the Salamander Grand Piano V3 (a Yamaha C5 recorded by Alexander Holm, CC BY 3.0),
   retuned, evened out and trimmed by tools/build_piano.py.
   13 loudness layers; only the notes a clip needs are fetched. Dampers, quick re-pedalling, sympathetic string resonance while
   the pedal is down, release and pedal sounds, and a small concert hall. Everything is mixed here, sample by sample, before it is
   heard, so a clip can't crackle on a slow phone and a download sounds exactly like the game. */
(function () {
  "use strict";
  const BASE = "piano/", VER = "?v=2";
  const NAMES = ["A", "C", "Ds", "Fs"], fileName = i => NAMES[i % 4] + (Math.floor((21 + 3 * i) / 12) - 1);   // sample i is MIDI note 21 + 3i
  // the MIDI velocity at the middle of each of the 16 recorded layers
  const CENTER = [13.5, 30.5, 35.5, 40, 45, 48.5, 53.5, 60.5, 68.5, 76.5, 84.5, 92.5, 100.5, 108.5, 116.5, 124];
  const db = x => Math.pow(10, x / 20);
  let info = null, infoLoading = null;
  const ready = () => (infoLoading = infoLoading || fetch(BASE + "piano.json" + VER).then(r => { if (!r.ok) throw new Error("piano.json"); return r.json(); }).then(j => (info = j)).catch(e => { infoLoading = null; throw e; }));

  /* ---------- loading: files are fetched once, then decoded separately for each pitch ---------- */
  const files = new Map(), buffers = new Map(), pending = new Map();      // name -> bytes; key -> [left, right]; key -> promise
  let active = 0; const queue = [];
  const slot = fn => new Promise((res, rej) => { queue.push(() => fn().then(res, rej).finally(() => { active--; next(); })); next(); });
  function next() { while (active < 10 && queue.length) { active++; queue.shift()(); } }
  function bytes(name) {
    if (!files.has(name)) {
      const get = (tries) => fetch(BASE + name + VER).then(r => { if (!r.ok) throw new Error(name); return r.arrayBuffer(); }).catch(e => { if (tries) return new Promise(r => setTimeout(r, 600)).then(() => get(tries - 1)); throw e; });
      const p = slot(() => get(2)); files.set(name, p); p.catch(() => files.delete(name));
    }
    return files.get(name);
  }
  const decode = (ctx, b) => new Promise((res, rej) => { const p = ctx.decodeAudioData(b, res, rej); if (p && p.catch) p.catch(rej); });
  /* Browsers change a playing sample's pitch with a crude interpolation that dulls it and adds false tones. Their file decoder
     resamples properly, so the pitch change is done there: decode for a slightly different sample rate, then play at ours. */
  const tuners = {};
  const tuner = rate => (tuners[rate.toFixed(2)] = tuners[rate.toFixed(2)] || new OfflineAudioContext(2, 1, rate));
  const channels = d => [d.getChannelData(0), d.getChannelData(d.numberOfChannels - 1)];
  async function decodeAt(sr, b, rate) {
    try {
      const oc = tuner(sr / rate);
      if (Math.abs(oc.sampleRate * rate / sr - 1) < 3e-4) return channels(await decode(oc, b.slice(0)));
    } catch (e) { /* older Safari only allows some rates: do it by hand below */ }
    const x = channels(await decode(tuner(sr), b.slice(0))), n = Math.floor(x[0].length / rate) - 17, T = 256, W = 16, tab = new Float32Array((T + 1) * W);
    for (let q = 0; q <= T; q++) for (let k = 0; k < W; k++) { const u = k - 7 - q / T; tab[q * W + k] = (u ? Math.sin(Math.PI * u) / (Math.PI * u) : 1) * (0.5 + 0.5 * Math.cos(Math.PI * u / 8.5)); }
    return x.map(d => { const o = new Float32Array(Math.max(0, n)); for (let i = 0; i < n; i++) { const p = i * rate, j = Math.floor(p), q = Math.round((p - j) * T) * W; let v = 0; for (let k = 0; k < W; k++) v += (d[j + k - 7] || 0) * tab[q + k]; o[i] = v; } return o; });
  }
  const keyOf = (store, file, rate) => store + "|" + file + "|" + rate.toFixed(6);     // store: "48000" for clips, "48000#3" for a download's own notes
  function get(store, file, rate) {
    const k = keyOf(store, file, rate);
    if (buffers.has(k)) return Promise.resolve(buffers.get(k));
    if (!pending.has(k)) pending.set(k, bytes(file).then(b => decodeAt(parseFloat(store), b, rate)).then(x => { buffers.set(k, x); return x; }).finally(() => pending.delete(k)));
    return pending.get(k);
  }

  /* ---------- the roll: notes with their loudness, layer, and what the dampers do to them ---------- */
  const GONE = 0.0012;                                      // about -58 dB: silent for our purposes
  const damperTau = m => 0.055 + 0.145 * Math.pow(Math.max(0, (89 - m) / 68), 1.4);    // heavy bass strings take longer to stop
  function prepare(midi) {
    const pedal = [], soft = [];
    midi.tracks.forEach(t => {
      (t.controlChanges[64] || []).forEach(c => pedal.push([c.time, c.value >= 0.5]));
      (t.controlChanges[67] || []).forEach(c => soft.push([c.time, c.value >= 0.5]));
    });
    pedal.sort((a, b) => a[0] - b[0]); soft.sort((a, b) => a[0] - b[0]);
    const moves = []; let prev = false;
    for (const [t, v] of pedal) { if (v !== prev) moves.push([t, v]); prev = v; }
    const after = (list, t) => { let lo = 0, hi = list.length; while (lo < hi) { const m = (lo + hi) >> 1; if (list[m][0] <= t) lo = m + 1; else hi = m; } return lo; };   // first entry later than t
    const down = (list, t) => { const i = after(list, t); return i > 0 && list[i - 1][1]; };
    const notes = [];
    midi.tracks.forEach(t => t.notes.forEach(n => {
      const raw = n.velocity * 127;                         // roll velocities run from 33 (pp) to 85 (ff)
      let vel = Math.max(18, Math.min(120, 21 + (raw - 33) * 1.75));
      if (down(soft, n.time)) vel = Math.max(18, vel * 0.87);        // una corda: softer and mellower
      notes.push({ name: n.name, midi: n.midi, time: n.time, keyUp: n.time + n.duration, vel });
    }));
    notes.sort((a, b) => a.time - b.time || a.midi - b.midi);
    const last = {};
    notes.forEach((n, k) => {
      n.seed = ((Math.imul(k + 1, 2654435761) ^ Math.imul(n.midi, 40503)) >>> 0) / 4294967296;
      const p = last[n.midi]; if (p) p.again = n.time;       // the same key struck again
      last[n.midi] = n;
    });
    for (const n of notes) {
      n.tau = damperTau(n.midi); n.damp = [];               // spans during which a damper rests on the string: [from, to, level at the start]
      n.off = Infinity;
      if (n.midi < 90) {                                     // the top strings have no dampers
        let t = n.keyUp, lev = 1;
        for (;;) {
          const i = after(moves, t), isDown = i > 0 && moves[i - 1][1];
          if (isDown) { if (i >= moves.length) break; t = moves[i][0]; continue; }
          const to = i < moves.length ? moves[i][0] : Infinity;
          n.damp.push([t, to, lev]);
          if (n.off === Infinity) n.off = t;
          lev *= Math.exp(-(to - t) / n.tau);
          if (lev < GONE) { n.end = t + n.tau * Math.log(n.damp[n.damp.length - 1][2] / GONE); break; }
          t = to;                                            // the pedal came back down before the string had stopped: it rings on
        }
      }
      if (n.end === undefined) n.end = Infinity;
      if (n.again !== undefined) n.end = Math.min(n.end, n.again + 0.45);
      if (n.off === Infinity) n.off = Math.min(n.end, n.time + 6);
      n.off = Math.max(n.time + 0.02, Math.min(n.off, n.again === undefined ? Infinity : n.again));
    }
    return { notes, pedalMoves: moves, dur: notes.length ? Math.max(...notes.slice(-300).map(n => Math.min(n.end, n.time + 14, n.off + 6))) + 2.4 : 0 };
  }
  /* loudness, layer and pitch need piano.json, so they are worked out once it has arrived */
  function voice(song) {
    if (song.voiced) return song;
    const lay = info.layers, lo = lay[0], hi = lay[lay.length - 1];
    let energy = 0;
    for (const n of song.notes) {
      let j = 0; while (j < 14 && CENTER[j + 1] < n.vel) j++;
      const x = Math.max(0, Math.min(15, j + (n.vel - CENTER[j]) / (CENTER[j + 1] - CENTER[j])));      // 0-15, in between layers
      const p = Math.min(28.999, (n.midi - 21) / 3), a = Math.floor(p), f = p - a, y = Math.min(14, Math.floor(x)), g = x - y, L = info.loud;
      n.loud = (L[a][y] * (1 - g) + L[a][y + 1] * g) * (1 - f) + (L[a + 1][y] * (1 - g) + L[a + 1][y + 1] * g) * f;
      // between two layers, choose either, in proportion: the tone changes smoothly and repeated notes never sound identical
      const v = Math.max(lo, Math.min(hi, 1 + Math.floor(x + n.seed))), i = Math.max(0, Math.min(29, Math.round((n.midi - 21) / 3)));
      n.i = i; n.v = v; n.gain = db(n.loud - info.level[i][v - lo]); n.x = x;
      n.rate = Math.pow(2, ((n.midi - 21 - 3 * i) * 100 + info.tuning[n.midi - 21] - info.measured[i]) / 1200);
      const ring = 2.6 * Math.pow(2, (60 - n.midi) / 24);    // rough natural decay (s), for the overall level only
      energy += Math.pow(10, n.loud / 10) * ring * 0.5 * (1 - Math.exp(-2 * Math.max(0.05, Math.min(n.off, n.end) - n.time) / ring));
    }
    const sec = song.notes.length ? song.notes[song.notes.length - 1].time - song.notes[0].time + 2 : 1;
    // bring every roll to a similar listening level, but leave a soft piece a little softer than a loud one
    const lufs = 1.32 * 10 * Math.log10(energy / sec + 1e-9) + 5.7;      // fitted to measured renders of eight rolls
    song.level = db(Math.max(-14, Math.min(12, (-17.5 - lufs) * 0.8)));
    song.voiced = true;
    return song;
  }
  const harmIdx = m => Math.max(0, Math.min(22, Math.round((m - 21) / 3)));
  const ROOM = [["hall.flac", 1], ["strings.flac", 1]];
  /* Every sound the notes starting in [from, to) make, in order: { file, rate, t (when it starts), end, gain, damp }.
     `until` is when listening stops. */
  function events(song, from, to, until) {
    if (!song.voiced) voice(song);
    const out = [], small = name => info.small[name];
    for (const n of song.notes) {
      if (n.time >= to) break;
      if (n.time < from) continue;
      const d = info.dur[n.i][n.v - info.layers[0]], stop = Math.min(n.end, until), t = n.time - info.pre / n.rate;
      const short = d > info.short + 0.8 && (stop - t) * n.rate < info.short - 0.25;      // over before the short copy ends
      out.push({ file: fileName(n.i) + "v" + n.v + (short ? "s" : "") + ".mp3", rate: n.rate, t, end: Math.min(stop, t + (short ? info.short : d) / n.rate), gain: n.gain, damp: n.damp, tau: n.tau, again: n.again });
      for (const [a, , l0] of n.damp) {                      // the dampers landing: the string's last ring, and the felt itself
        if (a >= until || (n.again !== undefined && a > n.again)) continue;
        const held = a - n.time, soft = 40 * Math.log10(127 / n.vel);
        if (l0 > 0.1 && held < 5) { const h = harmIdx(n.midi), f = "harm" + (n.vel < 45 ? "S" : "L") + fileName(h); out.push({ file: f + ".mp3", rate: Math.pow(2, (n.midi - 21 - 3 * h) / 12), t: a, end: a + 6, gain: small(f) * db(-7 - 0.21 * soft - 8 * held) * l0 }); }
        if (a === n.keyUp) { const f = "rel" + (n.midi - 20); out.push({ file: f + ".mp3", rate: 1, t: a, end: a + 1, gain: small(f) * db(-38 - 0.1 * soft) }); }
      }
    }
    song.pedalMoves.forEach(([t, dn], i) => { if (t >= from && t < to) { const f = (dn ? "pedalD" : "pedalU") + (1 + (i >> 1) % 2); out.push({ file: f + ".mp3", rate: 1, t, end: t + 5, gain: small(f) * db(-28) }); } });
    return out.sort((a, b) => a.t - b.t);
  }

  /* ---------- fast convolution: the room and the ringing strings ---------- */
  function FFT(n) {
    const bits = Math.log2(n), cos = new Float64Array(n / 2), sin = new Float64Array(n / 2), rev = new Uint32Array(n);
    for (let i = 0; i < n / 2; i++) { cos[i] = Math.cos(2 * Math.PI * i / n); sin[i] = Math.sin(2 * Math.PI * i / n); }
    for (let i = 0; i < n; i++) rev[i] = (rev[i >> 1] >> 1) | ((i & 1) << (bits - 1));
    return (re, im) => {
      for (let i = 0; i < n; i++) { const j = rev[i]; if (j > i) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
      for (let size = 2; size <= n; size *= 2) {
        const h = size >> 1, st = n / size;
        for (let i = 0; i < n; i += size) for (let j = i, k = 0; j < i + h; j++, k += st) {
          const c = cos[k], s = sin[k], a = re[j + h], b = im[j + h], x = a * c + b * s, y = b * c - a * s;
          re[j + h] = re[j] - x; im[j + h] = im[j] - y; re[j] += x; im[j] += y;
        }
      }
    };
  }
  let fft = null, fftN = 0;
  const spectra = {};                                        // file@rate@size -> the room's spectrum
  function convolver(file, rate, N, scale) {                 // block in, block out; the ringing carries over between blocks
    if (fftN !== N) { fft = FFT(N); fftN = N; }
    const ir = buffers.get(keyOf(String(rate), file, 1)), M = ir[0].length, id = file + rate + "/" + N;
    if (!spectra[id]) { const re = new Float32Array(N), im = new Float32Array(N); re.set(ir[0]); im.set(ir[1]); fft(re, im); spectra[id] = [re, im]; }
    const [HR, HI] = spectra[id], g = scale * info.small[file.split(".")[0]] * 48000 / rate / N; let tail = [new Float32Array(M), new Float32Array(M)], quiet = true;
    return (l, r) => {
      const B = l.length, idle = quiet && !l.some(x => x) && !r.some(x => x);
      if (idle) return [new Float32Array(B), new Float32Array(B)];
      const re = new Float32Array(N), im = new Float32Array(N); re.set(l); im.set(r); fft(re, im);
      // left and right travel together as the real and imaginary parts; take them apart, multiply, and put them back
      for (let k = 0; k <= N / 2; k++) {
        const j = (N - k) & (N - 1), a = re[k], b = im[k], c = re[j], d = im[j], e = HR[k], f = HI[k], p = HR[j], q = HI[j];
        const lr = (a + c) / 2, li = (b - d) / 2, rr = (b + d) / 2, ri = (c - a) / 2, ur = (e + p) / 2, ui = (f - q) / 2, vr = (f + q) / 2, vi = (p - e) / 2;
        const xr = lr * ur - li * ui, xi = lr * ui + li * ur, yr = rr * vr - ri * vi, yi = rr * vi + ri * vr;
        re[k] = xr - yi; im[k] = -(xi + yr); re[j] = xr + yi; im[j] = -(yr - xi);       // conjugated, so the forward transform inverts it
      }
      fft(re, im);
      const oL = new Float32Array(B), oR = new Float32Array(B), t2 = [new Float32Array(M), new Float32Array(M)];
      for (let i = 0; i < B; i++) { oL[i] = re[i] * g; oR[i] = -im[i] * g; }
      for (let i = 0; i < M && B + i < N; i++) { t2[0][i] = re[B + i] * g; t2[1][i] = -im[B + i] * g; }
      for (let i = 0; i < M; i++) { if (i < B) { oL[i] += tail[0][i]; oR[i] += tail[1][i]; } else { t2[0][i - B] += tail[0][i]; t2[1][i - B] += tail[1][i]; } }
      tail = t2; quiet = false;
      return [oL, oR];
    };
  }

  /* ---------- the renderer ---------- */
  const RES = 0.02, WET = 0.23;                              // how strongly the free strings, and the hall, answer
  /* Renders song time [start, stop) in blocks: next() gives [left, right] or null. With `cut`, the piano is hushed there. */
  function renderer(song, rate, store, { from, to, start, stop, cut = Infinity }) {
    const evs = events(song, from, to, Math.min(stop, cut + 1.2)), total = Math.ceil((stop - start) * rate), M = Math.round(3.05 * rate);
    let N = 1 << 17; while (N < Math.min(total, 6.5 * rate) + M) N *= 2;
    const B = Math.min(total, N - M), live = String(rate), lim = limiter(rate);
    let hall = null, banks = null, pos = 0, at = 0, active = [];
    // While the pedal is down every string is free, and the notes played set the others ringing. Two banks of strings take
    // turns, so one pedalling dies away under the dampers while the next begins clean.
    const free = []; let q = 0;
    song.pedalMoves.forEach(([t, dn], i) => { if (dn) { const up = i + 1 < song.pedalMoves.length ? song.pedalMoves[i + 1][0] : Infinity; if (up > start && t < stop) free.push([t, up, q]); q ^= 1; } });
    const state = [{ send: 0, hold: 0, i: 0 }, { send: 0, hold: 0, i: 0 }];
    const inBlock = p => evs.filter(e => e.t < start + (p + B) / rate && e.end > start + p / rate);
    const load = p => Promise.all(inBlock(p).map(e => get(store, e.file, e.rate)).concat(ROOM.map(([f, x]) => get(live, f, x))));
    function mix(e, L, R, n) {                               // add one sound to the block, with its dampers
      const x = buffers.get(keyOf(store, e.file, e.rate)); if (!x) return;
      const [xl, xr] = x, s0 = Math.round((e.t - start) * rate) - pos, i0 = Math.max(0, s0), i1 = Math.min(n, s0 + xl.length, Math.round((e.end - start) * rate) - pos);
      if (i1 <= i0) return;
      const marks = [];                                      // [first sample, level there, factor per sample]
      let base = 1; marks.push([-Infinity, 1, 1]);
      const k = e.tau ? Math.exp(-1 / (e.tau * rate)) : 1;
      for (const [a, b, l0] of e.damp || []) { const s = (a - start) * rate - pos; marks.push([s, l0, k]); if (b < Infinity) marks.push([(b - start) * rate - pos, l0 * Math.exp(-(b - a) / e.tau), 1]); }
      if (e.again !== undefined) {                           // the hammer hits the same string again
        const s = (e.again - start) * rate - pos; let m = marks.length - 1; while (marks[m][0] > s) m--; const lv = marks[m][2] === 1 ? marks[m][1] : marks[m][1] * Math.pow(marks[m][2], s - marks[m][0]); marks.length = m + 1; marks.push([s, lv, Math.min(marks[m][2], Math.exp(-1 / (0.06 * rate)))]);
      }
      for (let m = 0; m < marks.length; m++) {
        const a = Math.max(i0, Math.ceil(marks[m][0])), b = Math.min(i1, m + 1 < marks.length ? Math.ceil(marks[m + 1][0]) : i1); if (b <= a) continue;
        const f = marks[m][2]; let g = e.gain * base * (f === 1 ? marks[m][1] : marks[m][1] * Math.pow(f, a - marks[m][0]));
        if (f === 1) for (let i = a, j = a - s0; i < b; i++, j++) { L[i] += xl[j] * g; R[i] += xr[j] * g; }
        else for (let i = a, j = a - s0; i < b; i++, j++) { L[i] += xl[j] * g; R[i] += xr[j] * g; g *= f; }
      }
    }
    async function next() {
      if (pos >= total) return null;
      const n = Math.min(B, total - pos); await load(pos);
      if (!hall) { hall = convolver("hall.flac", rate, N, WET); banks = [0, 1].map(() => convolver("strings.flac", rate, N, RES)); }
      const L = new Float32Array(B), R = new Float32Array(B);
      while (at < evs.length && evs[at].t < start + (pos + n) / rate) active.push(evs[at++]);
      active = active.filter(e => e.end > start + pos / rate); for (const e of active) mix(e, L, R, n);
      const hush = (cut - start) * rate - pos, hk = Math.exp(-1 / (0.16 * rate));
      if (hush < n) { let g = hush >= 0 ? 1 : Math.pow(hk, -hush); for (let i = Math.max(0, Math.ceil(hush)); i < n; i++) { L[i] *= g; R[i] *= g; g *= hk; } }
      const oL = L.slice(), oR = R.slice(), fast = 1 - Math.exp(-1 / (0.02 * rate)), quick = 1 - Math.exp(-1 / (0.004 * rate)), damp = Math.exp(-1 / (0.11 * rate));
      banks.forEach((conv, w) => {
        const mine = free.filter(f => f[2] === w), st = state[w], sL = new Float32Array(B), sR = new Float32Array(B), hold = new Float32Array(n); let { send, hold: h, i: k } = st;
        const open = i => { const t = start + (pos + i) / rate; while (k < mine.length && t >= mine[k][1]) k++; return k < mine.length && t >= mine[k][0]; };
        let on = false;
        for (let i = 0; i < n; i++) { if (!(i & 31)) on = open(i); send += ((on ? 1 : 0) - send) * fast; if (send < 1e-6) send = 0; h = on ? h + (1 - h) * quick : h * damp; if (h < 1e-6) h = 0; sL[i] = L[i] * send; sR[i] = R[i] * send; hold[i] = h; }
        st.send = send; st.hold = h; st.i = k;
        const [yl, yr] = conv(sL, sR); let g = 1;
        for (let i = 0; i < n; i++) { if (i > hush) g = Math.pow(hk, i - hush); oL[i] += yl[i] * hold[i] * g; oR[i] += yr[i] * hold[i] * g; }
      });
      const [wl, wr] = hall(oL, oR), g = song.level;
      for (let i = 0; i < n; i++) { oL[i] = (oL[i] + wl[i]) * g; oR[i] = (oR[i] + wr[i]) * g; }
      pos += n;
      return lim(oL.subarray(0, n), oR.subarray(0, n), pos >= total);
    }
    const files = p => new Set(inBlock(p).map(e => keyOf(store, e.file, e.rate)));
    return { next, load, files, evs, get pos() { return pos; }, total, B };
  }

  /* ---------- clips ---------- */
  const TAIL = 1.3;                                          // the hall dying away after a clip
  const clips = new Map();                                   // "from|secs|rate" -> promise of an AudioBuffer, for the current puzzle
  function clip(ctx, song, from, secs) {
    const rate = ctx.sampleRate, id = from + "|" + secs + "|" + rate;
    if (clips.has(id)) return clips.get(id);
    const p = (async () => {
      await ready();
      const cut = from + secs + 0.1, r = renderer(song, rate, String(rate), { from, to: from + secs, start: from - 0.01, stop: cut + TAIL, cut });
      const buf = new AudioBuffer({ length: r.total, numberOfChannels: 2, sampleRate: rate }); let o = 0;
      for (let x; (x = await r.next());) { buf.copyToChannel(x[0], 0, o); buf.copyToChannel(x[1], 1, o); o += x[0].length; await new Promise(f => setTimeout(f, 0)); }
      const n = Math.round(0.5 * rate); for (let c = 0; c < 2; c++) { const d = buf.getChannelData(c); for (let i = 0; i < n; i++) d[d.length - 1 - i] *= i / n; }
      p.done = true; return buf;
    })();
    clips.set(id, p); p.catch(() => clips.delete(id));
    return p;
  }
  const clipReady = (ctx, song, from, secs) => { const p = !!ctx && clips.get(from + "|" + secs + "|" + ctx.sampleRate); return !!p && !!p.done; };
  function release() {                                       // a new puzzle: forget the last one's notes, keep the room
    clips.clear();
    for (const k of [...buffers.keys()]) if (!k.includes("#") && !k.includes(".flac")) buffers.delete(k);
    for (const k of [...files.keys()]) if (!k.includes(".flac")) files.delete(k);
  }

  /* ---------- whole-roll rendering for downloads ---------- */
  /* Catches peaks above -1 dB by turning down smoothly just before they arrive. Works across chunks. */
  function limiter(sr) {
    const LOOK = Math.round(sr * 0.005), CEIL = db(-1), rel = Math.exp(-1 / (sr * 0.15));
    let tail = [new Float32Array(LOOK), new Float32Array(LOOK)], env = 1, box = new Float32Array(LOOK).fill(1), bi = 0, acc = LOOK, first = true;
    return (l, r, end) => {
      const n = l.length + (end ? LOOK : 0), L = new Float32Array(LOOK + n), R = new Float32Array(LOOK + n);
      L.set(tail[0]); R.set(tail[1]); L.set(l, LOOK); R.set(r, LOOK);
      const need = new Float32Array(n), dq = new Int32Array(n + LOOK); let h = 0, q = 0;
      const want = i => { const p = Math.max(Math.abs(L[i]), Math.abs(R[i])); return p > CEIL ? CEIL / p : 1; }, w = new Float32Array(L.length);
      for (let i = 0; i < L.length; i++) w[i] = want(i);
      for (let i = 0; i < L.length; i++) { while (q > h && w[dq[q - 1]] >= w[i]) q--; dq[q++] = i; if (dq[h] <= i - LOOK - 1) h++; if (i >= LOOK) need[i - LOOK] = w[dq[h]]; }
      const oL = new Float32Array(n), oR = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        env = need[i] < env ? need[i] : 1 - (1 - env) * rel; if (env > need[i]) env = need[i];
        acc += env - box[bi]; box[bi] = env; bi = (bi + 1) % LOOK; const g = Math.min(1, acc / LOOK);
        oL[i] = Math.max(-CEIL, Math.min(CEIL, L[i] * g)); oR[i] = Math.max(-CEIL, Math.min(CEIL, R[i] * g));
      }
      tail = [L.slice(n), R.slice(n)]; const s = first ? LOOK : 0; first = false;
      return [oL.subarray(s), oR.subarray(s)];
    };
  }
  let renders = 0;
  async function renderChunks(song, rate, onChunk, onProgress) {
    await ready(); voice(song);
    const store = rate + "#" + ++renders, r = renderer(song, rate, store, { from: 0, to: Infinity, start: 0, stop: song.dur });
    for (let x; (x = await r.next());) {
      const keep = r.files(r.pos);                           // keep only what is still sounding, so a long roll fits in a phone's memory
      for (const k of [...buffers.keys()]) if (k.startsWith(store + "|") && !keep.has(k)) buffers.delete(k);
      r.load(r.pos).catch(() => {});                         // fetch the next stretch while this one is encoded
      await onChunk(x[0], x[1]); onProgress && onProgress(r.pos / r.total);
      await new Promise(f => setTimeout(f, 0));
    }
    for (const k of [...buffers.keys()]) if (k.startsWith(store + "|")) buffers.delete(k);
    for (const k of [...files.keys()]) if (!k.includes(".flac")) files.delete(k);
  }
  const RATE = 48000;                                        // what the piano was recorded at
  const toI16 = f => { const o = new Int16Array(f.length); for (let i = 0; i < f.length; i++) o[i] = Math.max(-32768, Math.min(32767, Math.round(f[i] * 32767 + Math.random() - Math.random()))); return o; };
  /* the MP3 encoder runs beside the renderer, in a worker */
  const ENCODER = `let e, hl = new Int16Array(0), hr = hl; const join = (a, b) => { const o = new Int16Array(a.length + b.length); o.set(a); o.set(b, a.length); return o; };
    onmessage = m => { const d = m.data, out = [];
      if (d.lame) { importScripts(d.lame); e = new lamejs.Mp3Encoder(2, d.rate, 320); return postMessage([]); }
      const L = join(hl, d.l), R = join(hr, d.r); let i = 0; const put = x => { if (x.length) out.push(new Uint8Array(x)); };
      for (; i + 1152 <= L.length; i += 1152) put(e.encodeBuffer(L.subarray(i, i + 1152), R.subarray(i, i + 1152)));
      hl = L.slice(i); hr = R.slice(i); if (d.end) { if (hl.length) put(e.encodeBuffer(hl, hr)); put(e.flush()); } postMessage(out); };`;
  async function renderMp3(song, onProgress) {
    const url = URL.createObjectURL(new Blob([ENCODER], { type: "text/javascript" })), w = new Worker(url), parts = [];
    let wait = [], failed = null; w.onmessage = m => { parts.push(...m.data); wait.shift()[0](); }; w.onerror = e => { failed = new Error(e.message || "MP3 encoder"); wait.forEach(x => x[1](failed)); wait = []; };
    const send = (m, t) => { const p = failed ? Promise.reject(failed) : new Promise((a, b) => { wait.push([a, b]); w.postMessage(m, t || []); }); p.catch(() => {}); return p; };
    try {
      let last = send({ lame: new URL("vendor/lame-1.2.1.min.js", document.baseURI).href, rate: RATE });
      await renderChunks(song, RATE, async (l, r) => { const before = last, L = toI16(l), R = toI16(r); last = send({ l: L, r: R }, [L.buffer, R.buffer]); await before; }, onProgress);
      await last; await send({ l: new Int16Array(0), r: new Int16Array(0), end: true });
      return new Blob(parts, { type: "audio/mpeg" });
    } finally { w.terminate(); URL.revokeObjectURL(url); }
  }
  async function renderWav(song, onProgress) {               // 24-bit
    const parts = []; let frames = 0;
    await renderChunks(song, RATE, (l, r) => {
      const out = new Uint8Array(l.length * 6);
      for (let i = 0, o = 0; i < l.length; i++) for (const x of [l[i], r[i]]) { const v = Math.round(x * 8388607); out[o++] = v & 255; out[o++] = (v >> 8) & 255; out[o++] = (v >> 16) & 255; }
      parts.push(out); frames += l.length;
    }, onProgress);
    const h = new DataView(new ArrayBuffer(44)), w = (o, s) => [...s].forEach((c, i) => h.setUint8(o + i, c.charCodeAt(0)));
    w(0, "RIFF"); h.setUint32(4, 36 + frames * 6, true); w(8, "WAVE"); w(12, "fmt "); h.setUint32(16, 16, true); h.setUint16(20, 1, true); h.setUint16(22, 2, true);
    h.setUint32(24, RATE, true); h.setUint32(28, RATE * 6, true); h.setUint16(32, 6, true); h.setUint16(34, 24, true); w(36, "data"); h.setUint32(40, frames * 6, true);
    return new Blob([h, ...parts], { type: "audio/wav" });
  }

  window.Piano = { ready, prepare, voice, clip, clipReady, release, renderMp3, renderWav, renderChunks, renderer, buffers };
})();
