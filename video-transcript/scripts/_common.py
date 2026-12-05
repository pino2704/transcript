"""Shared helpers for the video-transcript scripts: audio loading, transcript files, model loading."""
import os, re, shutil, site, subprocess, sys, wave

SR = 16000  # Whisper's sample rate
HERE = os.path.dirname(os.path.abspath(__file__))

for _s in (sys.stdout, sys.stderr):  # Windows consoles and redirected logs default to a legacy code page
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def cuda_lib_dirs():
    """Folders of the cuBLAS/cuDNN libraries installed by the pip nvidia-* wheels (bin on Windows, lib on Linux)."""
    return [p for sp in site.getsitepackages() for lib in ("cublas", "cudnn") for sub in ("bin", "lib")
            if os.path.isdir(p := os.path.join(sp, "nvidia", lib, sub))]


def _expose_cuda_libs():
    # CTranslate2 loads cuBLAS/cuDNN by name at run time, and the wheels keep them inside site-packages
    dirs = cuda_lib_dirs()
    if dirs and os.name == "nt":
        os.environ["PATH"] = os.pathsep.join(dirs) + os.pathsep + os.environ.get("PATH", "")
    elif dirs and sys.platform.startswith("linux"):
        cur = os.environ.get("LD_LIBRARY_PATH", "")
        if not all(d in cur.split(os.pathsep) for d in dirs):
            # the loader reads LD_LIBRARY_PATH only when a process starts, so restart once with it set
            os.environ["LD_LIBRARY_PATH"] = os.pathsep.join(dirs + ([cur] if cur else []))
            os.execv(sys.executable, [sys.executable] + sys.argv)


_expose_cuda_libs()


def require_env():
    try:
        import ctranslate2, faster_whisper, numpy  # noqa: F401
    except ImportError as e:
        sys.exit(f"FAILED missing dependency ({e}). Run setup_env.py, then use the Python interpreter it prints.")


# ---- time and transcript files

def tsec(t):
    """'hh:mm:ss,mmm', 'hh:mm:ss.mmm', 'mm:ss' or plain seconds -> seconds."""
    parts = [float(x) for x in str(t).strip().replace(",", ".").split(":")]
    return sum(v * 60 ** i for i, v in enumerate(reversed(parts)))


def ts(s, sep=","):
    ms = int(round(max(0.0, s) * 1000))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); sec, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{sec:02}{sep}{ms:03}"


def hms(s):
    return ts(s)[:8]


def srt_block(n, a, z, text):
    return f"{n}\n{ts(a)} --> {ts(z)}\n{text}\n\n"


def txt_line(a, z, text):
    return f"[{hms(a)}] {text}\n"


def read_srt(path):
    """-> [[start_s, end_s, text], ...]"""
    segs = []
    for block in re.split(r"\n\s*\n", open(path, encoding="utf-8").read().strip()):
        lines = block.split("\n")
        if len(lines) >= 3 and "-->" in lines[1]:
            a, z = lines[1].split("-->")
            segs.append([tsec(a), tsec(z), " ".join(lines[2:]).strip()])
    return segs


def write_transcript(outdir, segs):
    """Write transcript.srt and transcript.txt from [[start, end, text], ...]; returns the sorted segments."""
    segs = sorted(segs, key=lambda s: s[0])
    with open(os.path.join(outdir, "transcript.srt"), "w", encoding="utf-8") as f_srt, \
         open(os.path.join(outdir, "transcript.txt"), "w", encoding="utf-8") as f_txt:
        for n, s in enumerate(segs, 1):
            f_srt.write(srt_block(n, *s)); f_txt.write(txt_line(*s))
    return segs


def _norm(words):
    return [w.strip(".,!?;:\"'()[]").lower() for w in words]


def trim_repeat(before, text, after, limit=6):
    """Remove from `text` the words that already end `before` or already start `after`. A clip cut a little into
    its neighbours' audio repeats their last/first words."""
    w = text.split()
    for other, at_start in ((before.split(), True), (after.split(), False)):
        for k in range(min(limit, len(other), len(w) - 1), 0, -1):
            if at_start and _norm(other[-k:]) == _norm(w[:k]):
                w = w[k:]; break
            if not at_start and _norm(other[:k]) == _norm(w[-k:]):
                w = w[:-k]; break
    return " ".join(w)


def boilerplate_re():
    """One regex from hallucination_patterns.txt: text Whisper invents over music, applause and silence."""
    lines = [l.strip() for l in open(os.path.join(HERE, "hallucination_patterns.txt"), encoding="utf-8")]
    return re.compile("|".join(f"(?:{l})" for l in lines if l and not l.startswith("#")), re.I)


# ---- audio

def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg  # bundled copy installed by setup_env.py
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("ffmpeg not found. Run setup_env.py (it installs a bundled copy) or install ffmpeg.")


def extract_audio(src, outdir):
    """Any video/audio file -> <outdir>/audio.wav (16 kHz mono 16-bit, what Whisper expects). Reused if up to date."""
    wav = os.path.join(outdir, "audio.wav")
    if os.path.exists(wav) and os.path.getmtime(wav) >= os.path.getmtime(src):
        return wav
    tmp = os.path.join(outdir, "audio.part.wav")  # renamed when complete, so a killed run leaves no half file behind
    print(f"[audio] extracting from {os.path.basename(src)}", flush=True)
    r = subprocess.run([ffmpeg_exe(), "-y", "-v", "error", "-i", src, "-vn", "-ac", "1", "-ar", str(SR),
                        "-c:a", "pcm_s16le", tmp], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not os.path.exists(tmp):
        print(r.stderr.strip()[-800:], flush=True)
        sys.exit(f"ffmpeg could not read the audio of {src} (its message is above)")
    os.replace(tmp, wav)
    return wav


def load_audio(wav):
    import numpy as np
    with wave.open(wav) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (SR, 1, 2):
            sys.exit(f"{wav} is not 16 kHz mono 16-bit; delete it and run transcribe.py again")
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0


# ---- model and languages

def load_model(name="large-v3", device="auto", compute_type=None):
    import ctranslate2
    from faster_whisper import WhisperModel
    if device == "auto":  # a GPU counts only when the libraries setup_env.py installs for it are present
        device = "cuda" if ctranslate2.get_cuda_device_count() and cuda_lib_dirs() else "cpu"
    compute_type = compute_type or ("int8_float16" if device == "cuda" else "int8")
    print(f"[model] {name} on {device} ({compute_type}); the first use downloads it", flush=True)
    return WhisperModel(name, device=device, compute_type=compute_type)


def parse_langs(value):
    """'auto' | 'vi' | 'vi,en' -> list of Whisper language codes (or ['auto'])."""
    from faster_whisper.tokenizer import _LANGUAGE_CODES
    langs = [x.strip().lower() for x in (value or "auto").split(",") if x.strip()]
    bad = [l for l in langs if l != "auto" and l not in _LANGUAGE_CODES]
    if bad or (len(langs) > 1 and "auto" in langs):
        sys.exit(f"Unknown language code(s) {bad or langs}. Use codes such as: vi, en, zh, ja, ko, fr, de, es")
    return langs


class RestrictLanguages:
    """Proxy for the CTranslate2 model whose language detection can only answer with the allowed languages.
    Without it, accented speech is sometimes detected as a third language and comes out translated."""
    def __init__(self, model, langs):
        self._m, self._ok = model, {f"<|{l}|>" for l in langs}

    def __getattr__(self, name):
        return getattr(self._m, name)

    def detect_language(self, *a, **k):
        return [[(t, p) for t, p in r if t in self._ok] for r in self._m.detect_language(*a, **k)]


def decode_options(model, langs):
    """Whisper keyword arguments for the requested languages. Several languages -> the language is detected for
    every ~30 s chunk, restricted to those languages."""
    if langs == ["auto"]:
        return {}
    if len(langs) == 1:
        return {"language": langs[0]}
    if not isinstance(model.model, RestrictLanguages):
        model.model = RestrictLanguages(model.model, langs)
    return {"multilingual": True}
