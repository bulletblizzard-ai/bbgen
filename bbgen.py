#!/usr/bin/env python3
"""
bbgen - personal brainwave-entrainment track generator (binaural + isochronic + monaural)
Inspired by publicly described entrainment techniques, using only original synthesis.

Layers it can mix (all phase-locked to the same beat clock):
  - binaural pair(s)       : L = carrier - beat/2, R = carrier + beat/2   (needs headphones, crossfeed OFF)
  - harmonic layers        : extra binaural pairs at other carriers / beat multiples
  - isochronic pulses      : a tone switched on/off smoothly at the beat rate (works on speakers too)
  - monaural beat          : two close tones mixed in both ears
  - pink noise bed         : optional amplitude/pan modulation at the beat rate
  - drone                  : root + perfect fifth (A=432 based by default)
  - gamma bursts           : short 40 Hz pulses on top, at intervals

Usage:
  python3 bbgen.py --list
  python3 bbgen.py --preset alpha-calm
  python3 bbgen.py --preset deep-meditation --vary 7 --minutes 30
  python3 bbgen.py --config my_preset.json
"""
import argparse, json, math, os, sys, random
import numpy as np

SR_DEFAULT = 48000
BLOCK_SEC = 5.0


# ---------- schedule helpers ----------
def kf(*pairs):
    """keyframes in MINUTES -> list of (seconds, value)"""
    return [(float(t) * 60.0, float(v)) for t, v in pairs]


def mbt_beat_schedule(total_min, base=4.0, start=10.0, settle_min=6.0,
                      spike_to=8.0, spike_sec=40, spike_every_min=7.0,
                      dip_to=2.0, dip_sec=60, dip_every_min=11.0, rng=None):
    """Tom/MBT style: start at 10 Hz, slide to 4 Hz, short spikes to 8 Hz (stay awake),
    1-min dips to 2 Hz (twilight). rng adds jitter so every render is different."""
    j = (lambda a: a * (0.8 + 0.4 * rng.random())) if rng else (lambda a: a)
    T = total_min * 60.0
    pts = [(0.0, start), (settle_min * 60.0, base)]
    events = []
    t = settle_min * 60.0 + j(spike_every_min * 60.0)
    while t < T - 120:
        events.append((t, spike_to, spike_sec)); t += j(spike_every_min * 60.0)
    t = settle_min * 60.0 + j(dip_every_min * 60.0)
    while t < T - 180:
        events.append((t, dip_to, dip_sec)); t += j(dip_every_min * 60.0)
    events.sort()
    last_end = settle_min * 60.0
    for (t0, val, dur) in events:
        if t0 < last_end + 30:      # keep events apart
            continue
        ramp = 15.0
        pts += [(t0, base), (t0 + ramp, val), (t0 + ramp + dur, val), (t0 + 2 * ramp + dur, base)]
        last_end = t0 + 2 * ramp + dur
    pts.append((T, base))
    return pts


# ---------- presets (built from targets documented in the manuals) ----------
def presets(rng=None):
    return {
        "deep-meditation": dict(
            desc="MBT-style: carrier 512->256->128 Hz, 10->4 Hz theta, spikes to 8, dips to 2, pink noise",
            minutes=45,
            carrier=kf((0, 512), (6, 256), (24, 256), (30, 128), (45, 128)),
            beat=None, beat_fn=lambda m: mbt_beat_schedule(m, rng=rng),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0)],
            iso=None, noise=dict(gain=0.22, am_depth=0.0), drone=None, gamma=None),

        "alpha-calm": dict(
            desc="BE-style: steady 9 Hz alpha, 216 Hz carrier (A=432/2), soft drone + pink noise",
            minutes=20,
            carrier=kf((0, 216)), beat=kf((0, 9)),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0),
                    dict(carrier_mul=1.5, beat_mul=1.0, gain=0.35)],
            iso=None, noise=dict(gain=0.15, am_depth=0.15),
            drone=dict(root=108.0, gain=0.18), gamma=None),

        "theta-joy": dict(
            desc="5 Hz theta, binaural + phase-locked isochronic pulses, ambient bed",
            minutes=30,
            carrier=kf((0, 200)), beat=kf((0, 10), (4, 5), (30, 5)),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0),
                    dict(carrier_mul=2.0, beat_mul=2.0, gain=0.25)],
            iso=dict(freq=400.0, gain=0.18, sharp=2.0),
            noise=dict(gain=0.15, am_depth=0.2), drone=dict(root=108.0, gain=0.12), gamma=None),

        "deep-delta": dict(
            desc="Straight delta 4 Hz then 2 Hz (no ramp, like Deep Delta), low drone with fifth",
            minutes=30,
            carrier=kf((0, 150)), beat=kf((0, 4), (14, 4), (16, 2), (30, 2)),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0),
                    dict(carrier_mul=1.5, beat_mul=1.0, gain=0.3)],
            iso=None, noise=dict(gain=0.18, am_depth=0.1),
            drone=dict(root=72.0, gain=0.22), gamma=None),

        "focus-gamma": dict(
            desc="Beta 14->18 Hz with 40 Hz gamma bursts (short sessions only, max 1x/day)",
            minutes=20,
            carrier=kf((0, 300)), beat=kf((0, 10), (3, 14), (12, 18), (20, 16)),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0)],
            iso=dict(freq=600.0, gain=0.10, sharp=3.0),
            noise=dict(gain=0.15, am_depth=0.0), drone=None,
            gamma=dict(freq=40.0, every_sec=90, burst_sec=12, gain=0.35)),

        "sleep-descent": dict(
            desc="Sound-Asleep-style: 10 Hz -> 6 Hz -> 2 Hz over 40 min, slow fade-out",
            minutes=40,
            carrier=kf((0, 200), (40, 140)), beat=kf((0, 10), (12, 6), (30, 2), (40, 1.5)),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0)],
            iso=dict(freq=280.0, gain=0.08, sharp=1.5),
            noise=dict(gain=0.25, am_depth=0.08), drone=dict(root=72.0, gain=0.12),
            gamma=None, fade_out_sec=300),

        "infinity-descent": dict(
            desc="Infinity-style: 10 -> 1 Hz over 20 min, 1 -> 0.2 Hz (epsilon) over 10 min, then hold",
            minutes=40,
            carrier=kf((0, 220), (30, 160), (40, 160)),
            beat=kf((0, 10), (20, 1), (30, 0.2), (40, 0.2)),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0),
                    dict(carrier_mul=2.0, beat_mul=2.0, gain=0.25)],
            iso=None, noise=dict(gain=0.2, am_depth=0.0), drone=dict(root=80.0, gain=0.15), gamma=None),

        "gateway-style": dict(
            desc="Inspired by the CIA Gateway report: 10 -> 7 Hz -> 4-5 Hz theta, quiet tones masked by surf",
            minutes=40,
            carrier=kf((0, 200), (40, 180)),
            beat=kf((0, 10), (5, 7.5), (15, 7.5), (22, 5), (34, 4.2), (38, 7.5), (40, 10)),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0),
                    dict(carrier_mul=1.25, beat_mul=1.0, gain=0.5),
                    dict(carrier_mul=1.5, beat_mul=1.0, gain=0.35)],
            iso=None, noise=dict(gain=0.45, am_depth=0.0, pan_hz=0.03, swell_hz=0.08),
            drone=None, gamma=None, fade_out_sec=60),

        "schumann": dict(
            desc="7.83 Hz (Schumann) alpha/theta border, pink-noise 'rain' bed with slow panning",
            minutes=30,
            carrier=kf((0, 250)), beat=kf((0, 10), (5, 7.83), (30, 7.83)),
            layers=[dict(carrier_mul=1.0, beat_mul=1.0, gain=1.0),
                    dict(carrier_mul=0.5, beat_mul=0.5, gain=0.3)],
            iso=None, noise=dict(gain=0.3, am_depth=0.1, pan_hz=0.05), drone=None, gamma=None),
    }


# ---------- synthesis ----------
def pink_loop(seconds, sr, seed):
    """seamless (circular) stereo pink noise via FFT shaping, normalised to RMS 1"""
    n = int(seconds * sr)
    r = np.random.default_rng(seed)
    out = []
    for _ in range(2):
        spec = np.fft.rfft(r.standard_normal(n))
        f = np.fft.rfftfreq(n, 1 / sr); f[0] = f[1]
        spec /= np.sqrt(f)
        spec[f < 20] *= (f[f < 20] / 20.0) ** 2         # no rumble
        x = np.fft.irfft(spec, n)
        out.append(x / np.sqrt(np.mean(x ** 2)))
    return np.stack(out, 1).astype(np.float32)


def interp(t, pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return np.interp(t, xs, ys)


class Synth:
    """Streams the entrainment layer block by block; all oscillators phase-continuous."""
    def __init__(self, p, sr, seed=0, use_noise=True, use_drone=True):
        self.p, self.sr = p, sr
        self.T = p["minutes"] * 60.0
        self.beat_pts = p["beat"] if p.get("beat") else p["beat_fn"](p["minutes"])
        self.carrier_pts = p["carrier"]
        self.layers = p["layers"]; self.iso = p.get("iso")
        self.noise = p.get("noise") if use_noise else None
        self.drone = p.get("drone") if use_drone else None
        self.gamma = p.get("gamma")
        self.ph_beat = 0.0; self.ph_c = [0.0] * len(self.layers)
        self.ph_iso = 0.0; self.ph_dr = [0.0, 0.0]; self.ph_g = 0.0
        self.noise_buf = pink_loop(60.0, sr, seed + 1) if self.noise else None
        self.budget = sum(l["gain"] for l in self.layers) + (self.iso["gain"] if self.iso else 0) \
            + (self.noise["gain"] * 3.0 if self.noise else 0) + (self.drone["gain"] * 2 if self.drone else 0) \
            + (self.gamma["gain"] * 0.3 if self.gamma else 0)
        self.pos = 0

    def block(self, n):
        sr = self.sr; pos = self.pos
        t = (pos + np.arange(n)) / sr
        fb = interp(t, self.beat_pts); fc = interp(t, self.carrier_pts)
        phb = self.ph_beat + 2 * np.pi * np.cumsum(fb) / sr
        L = np.zeros(n); R = np.zeros(n)
        for i, l in enumerate(self.layers):
            phc = self.ph_c[i] + 2 * np.pi * np.cumsum(fc * l["carrier_mul"]) / sr
            bm = l["beat_mul"]
            L += l["gain"] * np.sin(phc - bm * phb / 2)
            R += l["gain"] * np.sin(phc + bm * phb / 2)
            self.ph_c[i] = float(phc[-1] % (2 * np.pi))
        fixed = np.stack([L, R], 1)                     # the binaural pairs: must never move
        iso = self.iso
        if iso:
            phi = self.ph_iso + 2 * np.pi * iso["freq"] * np.arange(1, n + 1) / sr
            s = iso["gain"] * ((1 + np.cos(phb)) / 2) ** iso.get("sharp", 2.0) * np.sin(phi)
            L += s; R += s
            self.ph_iso = float(phi[-1] % (2 * np.pi))
        nz_p = self.noise
        if nz_p:
            nz = self.noise_buf[(pos + np.arange(n)) % len(self.noise_buf)]
            g = nz_p["gain"] * (1 - nz_p.get("am_depth", 0) * (1 - np.cos(phb)) / 2)
            if nz_p.get("swell_hz"):   # slow ocean-surf swell (Gateway masked its tones with surf)
                g = g * (0.35 + 0.65 * (0.5 + 0.5 * np.sin(2 * np.pi * nz_p["swell_hz"] * t)) ** 2)
            if nz_p.get("pan_hz"):
                pan = 0.5 + 0.35 * np.sin(2 * np.pi * nz_p["pan_hz"] * t)
                L += g * nz[:, 0] * np.sqrt(2 * (1 - pan)); R += g * nz[:, 1] * np.sqrt(2 * pan)
            else:
                L += g * nz[:, 0]; R += g * nz[:, 1]
        dr = self.drone
        if dr:
            for k, mul in enumerate([1.0, 1.5]):     # root + perfect fifth
                ph = self.ph_dr[k] + 2 * np.pi * dr["root"] * mul * np.arange(1, n + 1) / sr
                s = dr["gain"] * (0.85 + 0.15 * np.sin(2 * np.pi * 0.03 * t + k)) * np.sin(ph) * (1.0 if k == 0 else 0.6)
                L += s; R += s
                self.ph_dr[k] = float(ph[-1] % (2 * np.pi))
        g = self.gamma
        if g:
            php = self.ph_g + 2 * np.pi * g["freq"] * np.arange(1, n + 1) / sr
            self.ph_g = float(php[-1] % (2 * np.pi))
            cyc = np.mod(t, g["every_sec"])
            gate = np.clip(np.minimum(cyc, g["burst_sec"] - cyc) / 2.0, 0, 1) * (cyc < g["burst_sec"])
            mod = 1 - g["gain"] * gate * (1 - np.cos(php)) / 2
            L *= mod; R *= mod
            fixed = fixed * mod[:, None]
        self.ph_beat = float(phb[-1])   # NOT wrapped: phb/2 is used, wrapping at 2*pi caused clicks
        self.pos += n
        self.last_fixed = fixed / self.budget
        return np.stack([L, R], 1) / self.budget, t


def soft_limit(x, th=0.9, room=0.08):
    """transparent below th; smooth knee above (continuous, so it can't click)"""
    a = np.abs(x)
    over = a > th
    if over.any():
        x = x.copy()
        x[over] = np.sign(x[over]) * (th + room * np.tanh((a[over] - th) / room))
    return x


class _Mover:
    """one mono sound source moving around the head (ITD + ILD + head shadow + behind-darkening + distance)"""
    def __init__(self, sr, h, rot_sec, direction=1, phase=0.0, dist_sec=None):
        self.sr, self.h, self.rot, self.dir, self.ph, self.dist = sr, h, rot_sec, direction, phase, dist_sec
        self.fhist = np.zeros(len(h) - 1); self.D = 64
        self.hd = np.zeros(self.D); self.hl = np.zeros(self.D); self.hb = np.zeros(self.D)
        # 'front' presence band ~2.5-5.5 kHz (Blauert's directional band for sounds in front)
        taps = len(h); k = np.arange(taps) - (taps - 1) / 2; win = np.blackman(taps)
        lpf = lambda fc: 2 * fc / sr * np.sinc(2 * fc / sr * k) * win
        self.hband = lpf(5500.0) - lpf(2500.0)

    def process(self, m, t):
        sr, n, D = self.sr, len(m), self.D
        ext = np.concatenate([self.fhist, m]); self.fhist = ext[-(len(self.h) - 1):]
        lp = np.convolve(ext, self.h, "valid"); g = (len(self.h) - 1) // 2
        bp = np.convolve(ext, self.hband, "valid")
        direct = ext[g: g + n]
        th = self.dir * (2 * np.pi * t / self.rot + 0.6 * np.sin(2 * np.pi * t / (self.rot * 3.7))) + self.ph
        s, c = np.sin(th), np.cos(th)                  # s>0 left, c>0 front
        lat = np.arcsin(np.clip(np.abs(s), 0, 1))
        itd = (0.0875 / 343.0) * (lat + np.sin(lat)) * sr      # Woodworth ITD in samples
        back = np.clip(-c, 0, 1)
        # distance: 0 = close, 1 = far (quieter, duller, more room)
        far = 0.5 - 0.5 * np.cos(2 * np.pi * t / self.dist) if self.dist else np.zeros(n)
        ed = np.concatenate([self.hd, direct]); el = np.concatenate([self.hl, lp]); eb = np.concatenate([self.hb, bp])
        self.hd = ed[-D:]; self.hl = el[-D:]; self.hb = eb[-D:]
        front = np.clip(c, 0, 1) ** 2 * (1 - 0.6 * far)
        top = len(ed) - 1
        out = []
        for side in (1, -1):
            near = (1 + side * s) / 2
            idx = D + np.arange(n) - np.where(side * s < 0, itd, 0.0)
            i0 = np.floor(idx).astype(int); fr = idx - i0; i1 = np.minimum(i0 + 1, top)
            dsig = ed[i0] * (1 - fr) + ed[i1] * fr
            lsig = el[i0] * (1 - fr) + el[i1] * fr
            bsig = eb[i0] * (1 - fr) + eb[i1] * fr
            shadow = np.clip(-side * s, 0, 1)            # this ear faces away from the source
            # front = full brightness in both ears; behind = darker; far ear = head shadow
            a = np.clip(1.0 - 0.7 * shadow - 0.5 * back - 0.25 * far, 0, 1)
            gain = (0.55 + 0.45 * near) * (1 - 0.35 * far) * (1 - 0.2 * front)
            out.append(gain * (a * dsig + (1 - a) * lsig + 0.25 * front * bsig - 0.25 * back * bsig))
        return np.stack(out, 1), far


class Spatial8D:
    """'8D': the music circles around your head.
    '16D' (mode=16): left and right parts of the music become two separate sources that
    circle in opposite directions at different speeds and drift closer/farther.
    Beats are added AFTER this, so they stay still and intact."""
    def __init__(self, sr, rot_sec=12.0, mode=8, reverb=0.18, seed=0):
        self.sr, self.rev, self.mode = sr, reverb, mode
        taps = 127; k = np.arange(taps) - (taps - 1) / 2; fc = 1800.0 / sr
        h = 2 * fc * np.sinc(2 * fc * k) * np.blackman(taps); h /= h.sum()
        if mode >= 16:
            self.movers = [_Mover(sr, h, rot_sec, 1, 0.0, dist_sec=rot_sec * 2.3),
                           _Mover(sr, h, rot_sec * 1.45, -1, np.pi, dist_sec=rot_sec * 3.1)]
        else:
            self.movers = [_Mover(sr, h, rot_sec)]
        r = np.random.default_rng(seed + 99); M = int(1.4 * sr); tt = np.arange(M) / sr
        self.irs = []
        for _ in range(2):
            ir = r.standard_normal(M) * np.exp(-6.9 * tt / 1.4)
            ir = np.convolve(ir, np.ones(6) / 6, "same"); ir[: int(0.02 * sr)] = 0
            self.irs.append(ir / np.sqrt(np.sum(ir ** 2)))
        self.tail = [np.zeros(M - 1), np.zeros(M - 1)]; self.Hc = {}

    def _reverb(self, m):
        n = len(m); M = len(self.irs[0]); N = 1 << int(np.ceil(np.log2(n + M - 1)))
        if N not in self.Hc: self.Hc[N] = [np.fft.rfft(ir, N) for ir in self.irs]
        X = np.fft.rfft(m, N); out = []
        for c in range(2):
            y = np.fft.irfft(X * self.Hc[N][c], N)[: n + M - 1]
            y[: M - 1] += self.tail[c]; out.append(y[:n]); self.tail[c] = y[n:].copy()
        return np.stack(out, 1)

    def process(self, b, t):
        if self.mode >= 16:
            srcs = [b[:, 0], b[:, 1]]
        else:
            srcs = [b.mean(1)]
        dry = 0; send = 0
        for mv, m in zip(self.movers, srcs):
            d, far = mv.process(m, t)
            dry = dry + d
            send = send + m * (0.7 + 0.8 * far)          # farther = more room sound
        dry = dry * (1.15 if self.mode < 16 else 0.95)
        return dry * (1 - self.rev) + self._reverb(send / len(srcs)) * self.rev * 1.4


def fade_env(t, T, fin, fout):
    e = np.clip(t / fin, 0, 1) * np.clip((T - t) / fout, 0, 1)
    return e * e * (3 - 2 * e)


def progress(pos, n, total):
    pct = int(pos / total * 100)
    if pct // 10 != int((pos - n) / total * 100) // 10:
        sys.stdout.write(f"\r  {pct:3d}%"); sys.stdout.flush()


def render(p, out_path, sr=SR_DEFAULT, peak_db=-12.0, seed=0, fmt="flac", bits=16, rot_sec=None, mode=8):
    syn = Synth(p, sr, seed)
    spat = Spatial8D(sr, rot_sec, mode=mode, reverb=0.25, seed=seed) if rot_sec else None
    total = int(syn.T * sr); block = int(BLOCK_SEC * sr)
    writer, close = open_writer(out_path, sr, fmt, bits)
    master = 10 ** (peak_db / 20)
    while syn.pos < total:
        n = min(block, total - syn.pos)
        x, t = syn.block(n)
        if spat is not None:            # move only the noise/drone/pulse bed; beats stay put
            fx = syn.last_fixed
            x = fx + spat.process(x - fx, t)
        out = x * (master * fade_env(t, syn.T, p.get("fade_in_sec", 20.0), p.get("fade_out_sec", 30.0)))[:, None]
        writer(out.astype(np.float32)); progress(syn.pos, n, total)
    close(); print()


def render_music(p, files, outdir, layer_db=-14.0, seed=0, bits=16, keep_noise=False, joined=None,
                 rot_sec=None, no_beats=False, mode=8, target_min=None):
    """Mix the entrainment layer under your own music files.
    The beat schedule is stretched over the whole playlist and continues across tracks,
    so an album becomes one continuous session. One output FLAC per input track (gapless)."""
    import soundfile as sf, shutil

    # quick look using the file headers (MP3 lengths can be estimates)
    infos = []
    for f in files:
        try:
            infos.append((f, sf.info(f)))
        except Exception as e:
            print(f"  ! skipping (can't open): {os.path.basename(f)}  [{e}]")
    if not infos:
        print("  No readable audio files."); return
    est = sum(i.frames / i.samplerate for _, i in infos)
    print(f"  {len(infos)} tracks, about {est / 60:.0f} min:")
    for f, i in infos:
        print(f"    {i.frames / i.samplerate / 60:7.1f} min  {os.path.basename(f)}")
    need_gb = est / 60 * 7.5 / 1024
    free_gb = shutil.disk_usage(os.path.dirname(os.path.abspath(outdir)) if os.path.exists(os.path.dirname(os.path.abspath(outdir))) else os.path.expanduser("~")).free / 1e9
    print(f"  output will be about {need_gb:.1f} GB (free space: {free_gb:.0f} GB)")
    if need_gb > free_gb * 0.9:
        print("  ! Not enough free space. Pick fewer/shorter files."); return
    if est > 4 * 3600 and sys.stdin.isatty():
        if input("  That's longer than 4 hours. Continue anyway? [y/n] ").strip().lower() != "y":
            print("  Cancelled."); return

    # pass 1: decode everything once -> REAL length + loudness; stop cleanly at damaged spots
    files, lens = [], {}
    acc = 0.0; cnt = 0
    for f, i in infos:
        got, bad = 0, False
        try:
            with sf.SoundFile(f) as fh:
                while True:
                    try:
                        b = fh.read(int(BLOCK_SEC * fh.samplerate), dtype="float32", always_2d=True)
                    except Exception:
                        bad = True; break
                    if not len(b): break
                    acc += float(np.sum(b.astype(np.float64) ** 2)); cnt += b.size; got += len(b)
        except Exception:
            bad = True
        if bad:
            print(f"  ! {os.path.basename(f)}: damaged after {got / i.samplerate / 60:.1f} min - using only the good part")
        if got > i.samplerate:          # keep if at least 1 s is usable
            files.append(f); lens[f] = (got, i.samplerate)
    if not files:
        print("  Nothing usable."); return
    seq = [(f, n) for f in files for n in [lens[f][0]]]
    if target_min:                      # cut down or loop the playlist to exactly this length
        want = target_min * 60.0; seq = []; acc_t = 0.0
        while acc_t < want - 0.5:
            for f in files:
                n, r = lens[f]
                take = min(n, int(round((want - acc_t) * r)))
                if take < r: break
                seq.append((f, take)); acc_t += take / r
                if acc_t >= want - 0.5: break
            else:
                continue
            break
        loops = len(seq) / len(files)
        print(f"  target {target_min:.0f} min: " + (f"playlist repeated ~{loops:.1f}x" if loops > 1 else "cut down") )
        joined = joined or f"{os.path.basename(outdir).replace('-mix', '')} {target_min:.0f}min"
    total_sec = sum(n / lens[f][1] for f, n in seq)
    music_rms = math.sqrt(acc / max(cnt, 1)) or 0.05

    # stretch preset over the real playlist length
    scale = (total_sec / 60.0) / p["minutes"]
    for key in ("carrier", "beat"):
        if p.get(key): p[key] = [(t * scale, v) for t, v in p[key]]
    p["minutes"] = total_sec / 60.0
    print(f"  session: {total_sec / 60:.1f} min, layer {layer_db:+.0f} dB vs music")
    infos = [sf.info(f) for f in files]

    # one output sample rate for the whole session; other rates are converted (soxr, high quality)
    rates = {info.samplerate for info in infos}
    out_sr = rates.pop() if len(rates) == 1 else 48000
    try:
        import soxr
    except ImportError:
        soxr = None
        if len(rates) or any(i.samplerate != out_sr for i in infos):
            print("  ! mixed sample rates and 'soxr' is missing: run  ~/bbgen-env/bin/pip install soxr")
    info_of = dict(zip(files, infos))

    def read_blocks(f, good):
        """yield float64 stereo blocks of file f (first `good` frames) at out_sr"""
        sr_in = info_of[f].samplerate
        rs = soxr.ResampleStream(sr_in, out_sr, 2, dtype="float32", quality="HQ") if (sr_in != out_sr and soxr) else None
        done = 0
        with sf.SoundFile(f) as fh:
            while done < good:
                try:
                    b = fh.read(min(int(BLOCK_SEC * sr_in), good - done), dtype="float32", always_2d=True)
                except Exception:
                    break
                if not len(b): break
                done += len(b)
                if b.shape[1] == 1: b = np.repeat(b, 2, 1)
                b = np.ascontiguousarray(b[:, :2])
                if rs is not None:
                    b = rs.resample_chunk(b)
                if len(b): yield b.astype(np.float64)
        if rs is not None:
            tail = rs.resample_chunk(np.zeros((0, 2), np.float32), last=True)
            if len(tail): yield tail.astype(np.float64)

    os.makedirs(outdir, exist_ok=True)
    syn = Synth(p, out_sr, seed, use_noise=keep_noise, use_drone=keep_noise)
    probe, _ = Synth(p, out_sr, seed, use_noise=keep_noise, use_drone=keep_noise).block(int(10 * out_sr))
    layer_gain = 0.0 if no_beats else music_rms * 10 ** (layer_db / 20) / (float(np.sqrt(np.mean(probe ** 2))) or 1e-6)
    spat = Spatial8D(out_sr, rot_sec, mode=mode, seed=seed) if rot_sec else None
    T_all = p["minutes"] * 60.0
    total_out = int(T_all * out_sr)
    tag = ((f"{mode}D") if rot_sec else "") + ("" if no_beats else (" bb" if rot_sec else "bb"))
    jw = None
    if joined:
        jw, jclose = open_writer(os.path.join(outdir, joined + ".flac"), out_sr, "flac", bits)
    for k_seq, (f, good) in enumerate(seq):
        base = os.path.splitext(os.path.basename(f))[0]
        if not joined and k_seq >= len(files): base = f"{base} ({k_seq // len(files) + 1})"
        if jw is None:
            w, c = open_writer(os.path.join(outdir, base + f" [{tag.strip()}].flac"), out_sr, "flac", bits)
        else:
            w = jw
        print(f"  {base}")
        for b in read_blocks(f, good):
            if syn.pos >= total_out: break
            b = b[: total_out - syn.pos]
            n = len(b)
            x, t = syn.block(n)
            if spat is not None:
                b = spat.process(b, t)
            env = fade_env(t, T_all, 30.0, 30.0)
            if target_min:                                         # smooth ending when cut
                b = b * np.clip((T_all - t) / 15.0, 0, 1)[:, None]
            mix = b * 0.89 + x * (layer_gain * env)[:, None]       # -1 dB music headroom
            mix = soft_limit(mix)                                  # sample-wise, no block switching
            w(mix.astype(np.float32))
            progress(syn.pos, n, total_out)
        print()
        if jw is None:
            c()
    if jw: jclose()
    print("  done")


def open_writer(path, sr, fmt, bits=16):
    if fmt == "flac":
        try:
            import soundfile as sf
            f = sf.SoundFile(path, "w", sr, 2, subtype=f"PCM_{bits}", format="FLAC")
            return f.write, f.close
        except ImportError:
            print("  (soundfile not installed -> writing WAV instead)")
            path = os.path.splitext(path)[0] + ".wav"
    import wave
    w = wave.open(path, "wb"); w.setnchannels(2); w.setsampwidth(3); w.setframerate(sr)
    def wr(x):
        i = (np.clip(x, -1, 1) * 8388607).astype("<i4")
        b = i.view(np.uint8).reshape(-1, 4)[:, :3]
        w.writeframes(b.tobytes())
    return wr, w.close


def main():
    ap = argparse.ArgumentParser(description="personal binaural/isochronic track generator")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--preset")
    ap.add_argument("--config", help="JSON file with your own preset")
    ap.add_argument("--minutes", type=float)
    ap.add_argument("--vary", type=int, help="seed: shifts carrier + event timing so tracks stay fresh")
    ap.add_argument("--peak-db", type=float, default=-12.0)
    ap.add_argument("--sr", type=int, default=SR_DEFAULT)
    ap.add_argument("--format", choices=["flac", "wav"], default="flac")
    ap.add_argument("--bits", type=int, choices=[16, 24], default=16, help="FLAC bit depth (16 is plenty, half the size)")
    ap.add_argument("--outdir", default=os.path.expanduser("~/Music/Binaural"))
    ap.add_argument("--music", nargs="+", help="your own audio files/folders: mix the beats under them")
    ap.add_argument("--layer-db", type=float, default=-14.0, help="beat layer level vs music (-20 subtle .. -8 clear)")
    ap.add_argument("--keep-noise", action="store_true", help="keep pink noise + drone under the music")
    ap.add_argument("--join", metavar="NAME", help="write the whole playlist as ONE continuous file")
    ap.add_argument("--8d", dest="eightd", type=float, nargs="?", const=12.0, metavar="SEC",
                    help="8D: music circles around your head, one turn every SEC seconds (default 12)")
    ap.add_argument("--16d", dest="sixteend", type=float, nargs="?", const=12.0, metavar="SEC",
                    help="16D: two sources circling opposite ways, drifting near/far")
    ap.add_argument("--no-beats", action="store_true", help="music mode without the beat layer (e.g. pure 8D)")
    a = ap.parse_args()

    rng = random.Random(a.vary) if a.vary is not None else None
    P = presets(rng)
    if a.list or not (a.preset or a.config):
        for k, v in P.items():
            print(f"  {k:18s} {v['minutes']:>3} min  {v['desc']}")
        return
    if a.config:
        with open(a.config) as fh: p = json.load(fh)
        for key in ("carrier", "beat"):
            p[key] = kf(*p[key])
        name = os.path.splitext(os.path.basename(a.config))[0]
    else:
        p = P[a.preset]; name = a.preset
    if a.minutes:
        scale = a.minutes / p["minutes"]
        for key in ("carrier", "beat"):
            if p.get(key): p[key] = [(t * scale, v) for t, v in p[key]]
        p["minutes"] = a.minutes
    if rng:  # freshness: move carrier a few % so the brain gets a new sound each time
        m = 0.92 + 0.16 * rng.random()
        p["carrier"] = [(t, v * m) for t, v in p["carrier"]]
        name += f"-v{a.vary}"
    if a.music:
        exts = (".mp3", ".flac", ".wav", ".ogg", ".opus", ".aiff", ".aif", ".m4a")
        files = []
        for m in a.music:
            if os.path.isdir(m):
                files += sorted(os.path.join(d, f) for d, _, fs in os.walk(m) for f in fs if f.lower().endswith(exts))
            else:
                files.append(m)
        dtag = "16d" if a.sixteend else ("8d" if a.eightd else "")
        outdir = os.path.join(a.outdir, ((f"{dtag}-only" + (f"-v{a.vary}" if a.vary is not None else "")) if a.no_beats and dtag else name) + (f"-{dtag}" if dtag and not a.no_beats else "") + "-mix")
        print(f"Mixing {name} under your music -> {outdir}")
        render_music(p, files, outdir, layer_db=a.layer_db, seed=a.vary or 0, bits=a.bits,
                     keep_noise=a.keep_noise, joined=a.join, rot_sec=a.sixteend or a.eightd, no_beats=a.no_beats,
                     mode=16 if a.sixteend else 8, target_min=a.minutes)
        print("Play with crossfeed OFF, balance centered.")
        return
    os.makedirs(a.outdir, exist_ok=True)
    if a.sixteend or a.eightd:
        name += "-16d" if a.sixteend else "-8d"
    out = os.path.join(a.outdir, f"{name}.{a.format}")
    print(f"Rendering {name} ({p['minutes']} min) -> {out}")
    render(p, out, sr=a.sr, peak_db=a.peak_db, seed=a.vary or 0, fmt=a.format, bits=a.bits,
           rot_sec=a.sixteend or a.eightd, mode=16 if a.sixteend else 8)
    print("Done. Play with crossfeed OFF, balance centered, low volume.")


if __name__ == "__main__":
    main()
