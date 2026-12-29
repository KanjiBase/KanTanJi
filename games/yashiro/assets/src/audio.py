"""Sound effects and music.

Impacts and UI clicks are Kenney's CC0 packs (copied and renamed; see CREDITS.md). The Japanese
voices (taiko, temple bell, suzu, koto stingers) and both music loops are synthesized here, with a
fixed seed, so they are ours and reproducible. Needs ffmpeg on PATH for the Ogg Vorbis encode.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import wave

import numpy as np

SR = 44100
KENNEY = {  # env var -> pack folder holding Audio/
    "interface": os.environ.get("KENNEY_INTERFACE", ""),
    "impact": os.environ.get("KENNEY_IMPACT", ""),
    "rpg": os.environ.get("KENNEY_RPG", ""),
}

COPIED = {
    "sfx.click": ("interface", "click_002.ogg"),
    "sfx.confirm": ("interface", "confirmation_002.ogg"),
    "sfx.back": ("interface", "back_002.ogg"),
    "sfx.open": ("interface", "maximize_006.ogg"),
    "sfx.close": ("interface", "minimize_006.ogg"),
    "sfx.upgrade": ("interface", "maximize_008.ogg"),
    "sfx.frost": ("interface", "glass_004.ogg"),
    "sfx.leak": ("interface", "error_004.ogg"),
    "sfx.hit": ("impact", "impactPunch_medium_000.ogg"),
    "sfx.hit.shielded": ("impact", "impactPlate_light_000.ogg"),
    "sfx.shatter": ("impact", "impactGlass_medium_001.ogg"),
    "sfx.build": ("impact", "impactWood_heavy_001.ogg"),
    "sfx.death": ("impact", "impactSoft_heavy_001.ogg"),
    "sfx.stomp": ("impact", "impactPunch_heavy_002.ogg"),
    "sfx.tower.hit": ("impact", "impactWood_medium_002.ogg"),
    "sfx.tower.destroyed": ("impact", "impactPlank_medium_003.ogg"),
    "sfx.arrow": ("rpg", "knifeSlice2.ogg"),
    "sfx.talisman": ("rpg", "bookFlip2.ogg"),
    "sfx.coin": ("rpg", "handleCoins.ogg"),
}

# the in-sen scale on D, the sound people hear as "Japanese"
SCALE = [0, 1, 5, 7, 10]
D3 = 146.83


def hz(step: int, base: float = D3) -> float:
    octave, idx = divmod(step, len(SCALE))
    return base * 2 ** (octave + SCALE[idx] / 12)


def env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / decay)


def koto(f: float, dur: float = 1.6, amp: float = 0.3) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for k in range(1, 9):
        fk = f * k * (1 + 0.0008 * k * k)
        out += np.sin(2 * np.pi * fk * t) / k ** 1.1 * np.exp(-t * (1.6 + k * 0.9))
    rng = np.random.default_rng(int(f))
    click = rng.standard_normal(n) * np.exp(-t * 300) * 0.25
    return (out + click) * amp * np.clip(t / 0.003, 0, 1)


def taiko(big: bool = True, amp: float = 0.9) -> np.ndarray:
    dur = 1.1 if big else 0.35
    n = int(dur * SR)
    t = np.arange(n) / SR
    f0 = 95 if big else 210
    f = f0 * (1 + 0.6 * np.exp(-t * 30))
    phase = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(phase) * np.exp(-t * (4 if big else 14))
    body += 0.35 * np.sin(phase * 1.52) * np.exp(-t * (7 if big else 20))
    rng = np.random.default_rng(7 if big else 8)
    noise = rng.standard_normal(n)
    noise = np.convolve(noise, np.ones(8) / 8, mode="same") * np.exp(-t * 60) * 0.5
    return np.tanh((body + noise) * 1.6) * amp


def ka(amp: float = 0.35) -> np.ndarray:
    """The rim click of a taiko."""
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(3)
    return (np.sin(2 * np.pi * 1800 * t) * 0.5 + rng.standard_normal(n) * 0.5) * np.exp(-t * 90) * amp


def bell(f: float = 110.0, dur: float = 6.0, amp: float = 0.5) -> np.ndarray:
    """A temple bell: inharmonic partials, a slow beat, a long tail."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for ratio, a, dec in ((0.5, 0.5, 3.5), (1.0, 1.0, 2.6), (1.183, 0.6, 2.0), (1.506, 0.45, 1.6),
                          (2.0, 0.35, 1.2), (2.74, 0.25, 0.8), (3.76, 0.15, 0.5)):
        out += a * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t / dec) * (1 + 0.15 * np.sin(2 * np.pi * 1.3 * t))
    strike = np.random.default_rng(5).standard_normal(n) * np.exp(-t * 80) * 0.2
    return (out + strike) / 3 * amp


def chime(amp: float = 0.35) -> np.ndarray:
    """The soft chime of a wrong answer: two low, gentle notes, never a buzzer."""
    a = bell(392.0, 1.4, 1.0)
    b = bell(349.2, 1.6, 1.0)
    out = np.zeros(int(1.9 * SR))
    out[: len(a)] += a
    off = int(0.18 * SR)
    out[off: off + len(b)] += b[: len(out) - off]
    return out * amp


def suzu(amp: float = 0.35) -> np.ndarray:
    n = int(1.2 * SR)
    out = np.zeros(n)
    rng = np.random.default_rng(11)
    for i in range(9):
        start = int(rng.uniform(0, 0.25) * SR)
        f = rng.uniform(2400, 3600)
        m = n - start
        t = np.arange(m) / SR
        out[start:] += np.sin(2 * np.pi * f * t) * np.exp(-t * rng.uniform(5, 9)) * (0.6 + 0.4 * np.sin(2 * np.pi * 30 * t))
    return out / 5 * amp


def thunder(amp: float = 0.7) -> np.ndarray:
    n = int(1.6 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(13)
    crack = rng.standard_normal(n) * np.exp(-t * 18)
    rumble = np.convolve(rng.standard_normal(n), np.ones(120) / 120, mode="same") * 6 * np.exp(-t * 2.2)
    return np.tanh((crack * 0.6 + rumble) * 1.2) * amp


def sequence(notes: list[tuple[float, np.ndarray]], dur: float) -> np.ndarray:
    out = np.zeros(int(dur * SR))
    for at, snd in notes:
        i = int(at * SR)
        m = min(len(snd), len(out) - i)
        if m > 0:
            out[i: i + m] += snd[:m]
    return out


def stinger(steps: list[int], gap: float, amp: float = 0.3) -> np.ndarray:
    notes = [(i * gap, koto(hz(s), 2.0, amp)) for i, s in enumerate(steps)]
    return sequence(notes, gap * len(steps) + 2.0)


def flute(f: float, dur: float, amp: float = 0.12) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - 0.3) / 0.4, 0, 1)
    ph = 2 * np.pi * np.cumsum(f * vib) / SR
    tone = np.sin(ph) + 0.25 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)
    breath = np.convolve(np.random.default_rng(int(f)).standard_normal(n), np.ones(6) / 6, mode="same") * 0.15
    shape = np.clip(t / 0.12, 0, 1) * np.clip((dur - t) / 0.3, 0, 1)
    return (tone + breath) * shape * amp


def loop(render, length: float, tail: float = 3.0) -> np.ndarray:
    """Render length+tail seconds and fold the tail onto the start, so the loop point is seamless."""
    full = render(length + tail)
    out = full[: int(length * SR)].copy()
    rest = full[int(length * SR):]
    out[: len(rest)] += rest
    return out


def battle_music() -> np.ndarray:
    bpm, bars = 96.0, 16
    beat = 60 / bpm
    length = bars * 4 * beat
    rng = np.random.default_rng(2026)

    def render(dur: float) -> np.ndarray:
        notes = []
        big, small, rim = taiko(True, 0.55), taiko(False, 0.3), ka(0.18)
        for bar in range(bars):
            b0 = bar * 4 * beat
            notes += [(b0, big), (b0 + 2 * beat, big)]
            notes += [(b0 + 1.5 * beat, small), (b0 + 3.5 * beat, small)]
            if bar % 4 == 3:
                notes += [(b0 + 3 * beat, small), (b0 + 3.25 * beat, small), (b0 + 3.75 * beat, small)]
            for k in range(8):
                if k % 2 == 1:
                    notes.append((b0 + k * beat / 2, rim))
            notes.append((b0, koto(hz(-5), 3.0, 0.22)))
            if bar % 2 == 1:
                notes.append((b0 + 2 * beat, koto(hz(-3), 2.0, 0.16)))
        step = 5
        for k in range(bars * 8):
            if rng.random() < 0.3:
                continue
            step = int(np.clip(step + rng.choice([-2, -1, -1, 1, 1, 2]), 2, 10))
            notes.append((k * beat / 2, koto(hz(step), 1.4, 0.17)))
        for bar in range(8, bars, 2):
            notes.append((bar * 4 * beat, flute(hz(int(rng.choice([7, 8, 9, 10]))), 3.6 * beat, 0.09)))
        return sequence(notes, dur)

    return loop(render, length)


def shrine_music() -> np.ndarray:
    bpm, bars = 66.0, 16
    beat = 60 / bpm
    length = bars * 4 * beat
    rng = np.random.default_rng(1188)

    def render(dur: float) -> np.ndarray:
        notes = []
        for bar in range(bars):
            b0 = bar * 4 * beat
            root = [0, 0, -2, 1][bar % 4]
            for k, s in enumerate((root, root + 2, root + 4, root + 5, root + 4, root + 2)):
                notes.append((b0 + k * beat * 0.66, koto(hz(s), 2.4, 0.13)))
            if bar % 4 == 0:
                notes.append((b0, bell(98.0, 7.0, 0.25)))
            if bar % 2 == 1 and rng.random() < 0.8:
                notes.append((b0 + 2 * beat, flute(hz(int(rng.choice([5, 7, 8]))), 2 * beat, 0.07)))
        return sequence(notes, dur)

    return loop(render, length, tail=6.0)


SYNTH = {
    "sfx.taiko": lambda: taiko(True, 0.9),
    "sfx.taiko.small": lambda: taiko(False, 0.7),
    "sfx.chime": chime,
    "sfx.bell": lambda: bell(110.0, 4.0, 0.7),
    "sfx.suzu": suzu,
    "sfx.lightning": thunder,
    "sfx.ability": lambda: sequence([(0, taiko(True, 0.7)), (0.12, taiko(False, 0.5)), (0.24, taiko(True, 0.8)),
                                     (0.24, suzu(0.3))], 1.6),
    "sfx.combo": lambda: stinger([5, 7, 9], 0.07, 0.3),
    "sfx.win": lambda: sequence([(0, taiko(True, 0.6)), (0, stinger([0, 2, 4, 5, 7, 10], 0.14, 0.28))], 3.2),
    "sfx.lose": lambda: stinger([7, 5, 4, 1, 0], 0.26, 0.26),
    "sfx.wave": lambda: sequence([(0, taiko(True, 0.8)), (0.45, taiko(True, 0.8)), (0.7, taiko(False, 0.6))], 1.9),
}

MUSIC = {"music.battle": battle_music, "music.shrine": shrine_music}


def write_ogg(samples: np.ndarray, dst: str, quality: int) -> None:
    # Every generated sound peaks at the same level, so the mixer's volumes mean the same thing.
    samples = samples / np.max(np.abs(samples)) * 0.9
    pcm = (samples * 32767).astype("<i2")
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "x.wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, "-c:a", "libvorbis", "-q:a", str(quality),
                        "-fflags", "+bitexact", "-flags:a", "+bitexact", "-map_metadata", "-1", dst],
                       check=True)


def build(out: str) -> dict:
    entries = {}
    os.makedirs(f"{out}/sfx", exist_ok=True)
    os.makedirs(f"{out}/music", exist_ok=True)
    for aid, (pack, name) in COPIED.items():
        rel = f"sfx/{aid[4:].replace('.', '_')}.ogg"
        dst = f"{out}/{rel}"
        if KENNEY[pack]:
            shutil.copyfile(os.path.join(KENNEY[pack], "Audio", name), dst)
        if not os.path.exists(dst):
            raise SystemExit(f"{dst} missing: set KENNEY_{pack.upper()} to the extracted pack")
        entries[aid] = {"type": "sound", "path": rel}
    for aid, fn in SYNTH.items():
        rel = f"sfx/{aid[4:].replace('.', '_')}.ogg"
        write_ogg(fn(), f"{out}/{rel}", 5)
        entries[aid] = {"type": "sound", "path": rel}
    for aid, fn in MUSIC.items():
        rel = f"music/{aid[6:]}.ogg"
        write_ogg(fn(), f"{out}/{rel}", 3)
        entries[aid] = {"type": "sound", "path": rel, "loop": True}
    return entries
