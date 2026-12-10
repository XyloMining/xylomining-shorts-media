"""Narration. One audio file per scene so scene timings are exact.

Supplied voice-over: voiceovers/<video folder>.mp3 overrides everything below (e.g. ElevenLabs downloads).
backend auto: kokoro (offline neural, free) -> edge-tts (unofficial, needs Microsoft access)
           -> pyttsx3 (offline, Windows SAPI) -> espeak-ng -> silent timing track.
Captions are always burned in, so a silent fallback still gives a watchable Short.
"""
import asyncio
import pathlib
import re
import shutil
import subprocess

from .config import ROOT
from .util import get_logger, retry

PAD = 0.30  # default pause after each scene (config tts.pad_seconds overrides)


def ffprobe_duration(path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def _ff(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def _edge(cfg, text, out):
    import edge_tts

    t = cfg["tts"]

    async def go():
        await edge_tts.Communicate(text, t["voice"], rate=t.get("rate", "+0%")).save(str(out))

    retry(lambda: asyncio.run(go()), tries=3, base=2, what="edge-tts")
    if not pathlib.Path(out).exists() or pathlib.Path(out).stat().st_size < 1000:
        raise RuntimeError("edge-tts produced no audio")


_KOKORO = None


def _kokoro(cfg, text, out):
    """Offline open-source neural TTS (Kokoro-82M via kokoro-onnx). Model fetched by `python -m yt_auto setup`."""
    global _KOKORO
    import soundfile as sf
    from kokoro_onnx import Kokoro

    t = cfg["tts"]
    d = pathlib.Path(t.get("kokoro_model_dir", "models"))
    d = d if d.is_absolute() else ROOT / d
    model, voices = d / "kokoro-v1.0.onnx", d / "voices-v1.0.bin"
    if not model.exists() or not voices.exists():
        raise RuntimeError("Kokoro model files missing - run: python -m yt_auto setup")
    if _KOKORO is None:
        _KOKORO = Kokoro(str(model), str(voices))
    samples, sr = _KOKORO.create(text, voice=t.get("kokoro_voice", "bm_george"), speed=float(t.get("kokoro_speed", 1.0)),
                                 lang=t.get("kokoro_lang", "en-gb"))
    if isinstance(out, list):  # clause mode: hand the samples back instead of writing a file
        return samples, sr
    sf.write(str(out), samples, sr, format="WAV")


CLAUSE_SPLIT = re.compile(r"(?<=[,.;:?!])\s+")


def _kokoro_clauses(cfg, text, out):
    """Synthesise clause by clause so each clause's start/end is MEASURED (caption sync). Returns [{text,start,end}]."""
    import numpy as np
    import soundfile as sf

    gaps = cfg["tts"].get("clause_gap_seconds", {"comma": 0.10, "end": 0.22})
    parts = [c for c in CLAUSE_SPLIT.split(text.strip()) if c]
    chunks, clauses, t, sr = [], [], 0.0, 24000
    for k, c in enumerate(parts):
        samples, sr = _kokoro(cfg, c, [])
        dur = len(samples) / sr
        clauses.append({"text": c, "start": t, "end": t + dur})
        chunks.append(samples)
        t += dur
        if k < len(parts) - 1:
            g = gaps["end"] if c[-1] in ".?!" else gaps["comma"]
            chunks.append(np.zeros(int(g * sr), dtype=samples.dtype))
            t += g
    sf.write(str(out), np.concatenate(chunks), sr, format="WAV")
    return clauses


def _pyttsx3(cfg, text, out):
    import pyttsx3

    e = pyttsx3.init()
    e.save_to_file(text, str(out))
    e.runAndWait()
    if not pathlib.Path(out).exists():
        raise RuntimeError("pyttsx3 produced no audio")


def _espeak(cfg, text, out):
    exe = shutil.which("espeak-ng") or shutil.which("espeak")
    if not exe:
        raise RuntimeError("espeak not installed")
    subprocess.run([exe, "-w", str(out), text], check=True)


def _silent(cfg, text, out):
    secs = max(1.5, len(text.split()) / cfg["tts"]["words_per_second_fallback"])
    _ff("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{secs:.2f}", "-f", "wav", str(out))


_SPOKEN = [  # unit abbreviations are always spoken in full (captions keep the written form)
    (re.compile(r"\bW/TH\b"), "watts per terahash"),
    (re.compile(r"\bJ/TH\b"), "joules per terahash"),
    (re.compile(r"\bTH/s\b"), "terahash per second"),
    (re.compile(r"\bTHs?\b"), "terahash"),
    (re.compile(r"(?<=\d)\s?W\b"), " watts"),
    (re.compile(r"\bW\b"), "watts"),
]


def spoken(text: str) -> str:
    """Text as it should be read aloud: TH -> terahash, W -> watts."""
    for rx, rep in _SPOKEN:
        text = rx.sub(rep, text)
    return text


def _lufs_of(wavs, default=-16.0):
    """Integrated loudness (LUFS) of the given wav files joined together."""
    try:
        cmd = ["ffmpeg", "-nostats", "-loglevel", "info"]
        for w in wavs:
            cmd += ["-i", str(w)]
        n = len(wavs)
        cmd += ["-filter_complex", "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1,ebur128=peak=true", "-f", "null", "-"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        m = re.findall(r"\bI:\s+(-?[\d.]+) LUFS", r.stderr)
        return max(-30.0, min(-14.0, float(m[-1]))) if m else default
    except Exception:  # noqa: BLE001
        return default


def _outro_file(cfg):
    """Optional spoken sign-off (config tts.outro_file, default voiceovers/outro.mp3) appended to every video."""
    f = pathlib.Path(cfg["tts"].get("outro_file", "voiceovers/outro.mp3"))
    f = f if f.is_absolute() else ROOT / f
    return f if f.exists() else None


def _external_file(cfg, workdir):
    """A hand-supplied voice-over (e.g. downloaded from ElevenLabs) named after the video folder, if one exists:
    voiceovers/<folder>.(mp3|wav|m4a). Returns a Path or None."""
    d = pathlib.Path(cfg["tts"].get("external_dir", "voiceovers"))
    d = d if d.is_absolute() else ROOT / d
    for ext in ("mp3", "wav", "m4a"):
        f = d / f"{workdir.parent.name}.{ext}"
        if f.exists():
            return f
    return None


def _split_external(src, texts, workdir):
    """Cut one narration file into one raw file per scene and measure caption timing.

    Every clause (text between , . ; : ? !) is matched to a real pause in the audio (ffmpeg silencedetect) by a
    monotonic dynamic-programming alignment against the word-count estimate, so timing is anchored to the actual
    audio at every pause and cannot drift. Returns (raw paths, per-scene clause lists [{text,start,end}] relative
    to each scene's own start)."""
    total = ffprobe_duration(src)
    r = subprocess.run(["ffmpeg", "-i", str(src), "-af", "silencedetect=noise=-38dB:d=0.10", "-f", "null", "-"],
                       capture_output=True, text=True)
    st = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    if len(en) < len(st):
        en.append(total)
    sil = [(max(0.0, a), b) for a, b in zip(st, en)]
    lead = sil[0][1] if sil and sil[0][0] <= 0.05 else 0.0
    tail = sil[-1][0] if sil and sil[-1][1] >= total - 0.05 else total
    inner = [x for x in sil if x[0] > lead + 0.15 and x[1] < tail - 0.15]

    clauses, scene_of = [], []
    for si, t in enumerate(texts):
        for c in [c for c in CLAUSE_SPLIT.split(t.strip()) if c]:
            clauses.append(c)
            scene_of.append(si)
    wts = [max(1, len(c.split())) + (1.2 if c[-1] in ".?!" else 0.5 if c[-1] in ",;:" else 0) for c in clauses]
    span, W = tail - lead, sum(wts)
    est, acc = [], 0.0
    for w in wts[:-1]:
        acc += w
        est.append(lead + span * acc / W)
    M, S = len(est), len(inner)
    SKIP = 2.0
    INF = 1e18
    # dp[k][j]: best cost with boundary k assigned to silence j (j == -1: unassigned); choose monotonic silences
    import functools

    @functools.lru_cache(maxsize=None)
    def best(k, jmin):
        if k == M:
            return 0.0, ()
        opts = [(SKIP + best(k + 1, jmin)[0], None, jmin)]
        for j in range(jmin, S):
            m = (inner[j][0] + inner[j][1]) / 2
            if abs(m - est[k]) > 6:
                if m > est[k]:
                    break
                continue
            opts.append((abs(m - est[k]) + best(k + 1, j + 1)[0], j, j + 1))
        c, j, nj = min(opts, key=lambda o: o[0])
        return c, ((j,) + best(k + 1, nj)[1])

    import sys
    sys.setrecursionlimit(10000)
    pick = best(0, 0)[1]
    # boundary positions as (end_of_previous_clause, start_of_next_clause)
    bs = []
    for k in range(M):
        if pick[k] is not None:
            bs.append(inner[pick[k]])
        else:
            bs.append(None)
    # interpolate unassigned boundaries between assigned neighbours by weight
    pts = [(lead, lead)] + [b if b else None for b in bs] + [(tail, tail)]
    idx = [i for i, p in enumerate(pts) if p]
    cum = [0.0]
    for w in wts:
        cum.append(cum[-1] + w)
    for a_, b_ in zip(idx, idx[1:]):
        for i in range(a_ + 1, b_):
            lo, hi = pts[a_][1], pts[b_][0]
            x = lo + (hi - lo) * (cum[i] - cum[a_]) / (cum[b_] - cum[a_])
            pts[i] = (x, x)
    n_c = len(clauses)
    starts = [pts[i][1] for i in range(n_c)]
    ends = [pts[i + 1][0] for i in range(n_c)]
    # scene cut = middle of the pause after each scene's last clause (or the point if unassigned)
    cuts, raws, out_clauses = [0.0], [], []
    for si in range(len(texts)):
        last = max(i for i, s_ in enumerate(scene_of) if s_ == si)
        cuts.append(total if si == len(texts) - 1 else (ends[last] + starts[last + 1]) / 2)
    for si in range(len(texts)):
        t0, t1 = cuts[si], cuts[si + 1]
        raw = workdir / f"raw_{si}.wav"
        _ff("-i", str(src), "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-ar", "44100", "-ac", "1", str(raw))
        raws.append(raw)
        out_clauses.append([{"text": clauses[i], "start": max(0.0, starts[i] - t0), "end": min(t1 - t0, ends[i] - t0)}
                            for i in range(n_c) if scene_of[i] == si])
    return raws, out_clauses


def synthesize(cfg, narrations, workdir: pathlib.Path):
    """Returns (wav_path, scenes) where scenes = [{start, end, speech}] in seconds."""
    log = get_logger()
    pad = float(cfg["tts"].get("pad_seconds", PAD))
    workdir.mkdir(parents=True, exist_ok=True)
    pref = cfg["tts"]["backend"]
    chain = {"auto": [("kokoro", _kokoro), ("edge", _edge), ("pyttsx3", _pyttsx3), ("espeak", _espeak), ("silent", _silent)],
             "kokoro": [("kokoro", _kokoro)], "edge": [("edge", _edge)], "pyttsx3": [("pyttsx3", _pyttsx3)], "espeak": [("espeak", _espeak)],
             "silent": [("silent", _silent)]}[pref]
    used = None
    wavs, scenes, t = [], [], 0.0
    ext = _external_file(cfg, workdir)
    ext_raws, ext_clauses = _split_external(ext, [spoken(n) for n in narrations], workdir) if ext else (None, None)
    if ext:
        used = "external"
        log.info("using supplied voice-over %s", ext.name)
    for i, text in enumerate(narrations):
        text = spoken(text)
        raw = workdir / f"raw_{i}.audio"
        ok = False
        clauses = None
        if ext_raws:
            raw, ok, clauses = ext_raws[i], True, ext_clauses[i]
        for name, fn in ([] if ok else (chain if used is None else [c for c in chain if c[0] == used])):
            try:
                if name == "kokoro" and cfg["tts"].get("clause_sync"):
                    clauses = _kokoro_clauses(cfg, text, raw)
                else:
                    fn(cfg, text, raw)
                used, ok = name, True
                break
            except Exception as e:  # noqa: BLE001
                log.warning("tts backend %s failed: %s", name, str(e)[:200])
        if not ok:
            raise RuntimeError("no TTS backend worked")
        speech = ffprobe_duration(raw)
        wav = workdir / f"scene_{i}.wav"
        _ff("-i", str(raw), "-ar", "44100", "-ac", "1", "-af", f"apad=pad_dur={pad}", str(wav))
        wavs.append(wav)
        scenes.append({"start": t, "end": t + speech + pad, "speech": speech, "clauses": clauses})
        t += speech + pad
    outro = _outro_file(cfg)
    start = str(cfg["tts"].get("outro_start_date", "") or "")
    m = re.match(r"(\d{4}-\d{2}-\d{2})", workdir.parent.name)
    if outro and start and m and m.group(1) < start:  # Shorts for slots before the start date keep no outro
        outro = None
    if outro:  # channel sign-off after the last scene: extends that scene's screen time, captions unaffected
        ow = workdir / "outro.wav"
        target = _lufs_of(wavs)  # match the narration's own loudness so the outro never sticks out
        _ff("-i", str(outro), "-ar", "44100", "-ac", "1", "-af", f"loudnorm=I={target:.1f}:TP=-1.5:LRA=7,apad=pad_dur=0.2", str(ow))
        od = ffprobe_duration(ow)
        wavs.append(ow)
        scenes[-1]["end"] += od
        t += od
        log.info("outro appended (%.1fs)", od)
    lst = workdir / "list.txt"
    lst.write_text("".join(f"file '{w.resolve().as_posix()}'\n" for w in wavs))
    out = workdir / "narration.wav"
    _ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out))
    master = cfg["tts"].get("master", "")
    if master and used not in ("silent", "external"):
        mastered = workdir / "narration_master.wav"
        _ff("-i", str(out), "-af", master, "-ar", "44100", str(mastered))
        out = mastered
    log.info("narration via %s, %.1fs", used, t)
    return out, scenes, used
