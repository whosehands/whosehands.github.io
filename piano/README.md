# Piano samples

Salamander Grand Piano V3 (a Yamaha C5) by Alexander Holm, licensed CC BY 3.0 (see `LICENSE-CC-BY-3.0.txt`).
Source: https://archive.org/details/SalamanderGrandPianoV3, via https://github.com/sfzinstruments/SalamanderGrandPiano

Built by `tools/build_piano.py` from the 48 kHz, 24-bit originals. Changes:

- Thirteen of the sixteen loudness layers (v2 to v14, the ones piano rolls reach), with their full natural decay. Files ending in `s` are 3.6-second copies for notes that are damped sooner. (`Ds` = D sharp, `Fs` = F sharp.)
- Every note trimmed to start 4 ms before its attack.
- Loudness, tone and left-right balance evened out between neighbouring notes.
- `piano.json` holds the measured pitch of each note, a stretched tuning worked out from the strings' inharmonicity, and loudness tables; `piano.js` applies them.
- Encoded as VBR MP3 (LAME V0).
- `hall.flac` (a small concert hall) and `strings.flac` (sympathetic string resonance) are computed by the build script, not recorded.
