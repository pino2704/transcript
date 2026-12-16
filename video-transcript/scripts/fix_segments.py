"""Decode parts of a finished transcript again, or delete them. Rewrites transcript.srt and transcript.txt.

  python fix_segments.py OUT --redo 00:23:35 00:29:20 vi
  python fix_segments.py OUT --redo 00:23:35 00:24:40 vi --prompt "Bộ Giáo dục và Đào tạo, Đại học X." --context --no-vad
  python fix_segments.py OUT --drop 02:38:14 02:38:20
  python fix_segments.py OUT --rescue vi

  python fix_segments.py OUT --replace "học bỏng" "học bổng" --replace "Bộ Giúp Đào Tạo" "Bộ Giáo dục và Đào tạo"

A window is START END in seconds or hh:mm:ss, as printed in transcript.txt: every segment that starts inside it is
replaced. Use the timestamp of the first wrong segment as START and of the first good segment after it as END.
A window that lies in a gap, with no segment starting inside it, only adds text: that is how a hole is filled.
--rescue needs no window: it takes every stretch that still reads like subtitle boilerplate, after the --redo and
--drop windows, and decodes it again in short pieces cut several ways, keeping the pieces that come out clean.
--redo, --drop and --replace can be repeated; --dry-run prints the result without writing. The previous version is kept as
transcript_before_fix.srt.
"""
import argparse, os, shutil, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c

# (piece length, length of the first piece) in seconds, tried in this order. On a noisy recording whether a stretch
# decodes or turns into boilerplate depends on where it is cut, so each stretch gets several cuts.
CUTS = [(10, 0), (10, 5), (8, 0), (8, 4), (12, 0), (12, 6), (6, 0), (6, 3), (15, 0), (15, 7)]


def pieces(a, z, length, first):
    """Cut a..z into pieces of `length` s, the first one `first` s long (0: a full piece); none under 2.5 s."""
    cuts = [x for x in (a + first + k * length for k in range(int((z - a) / length) + 2)) if a + 2.5 < x < z - 2.5]
    return list(zip([a] + cuts, cuts + [z]))


def free_part(a, z, taken):
    """The part of a..z that no piece in `taken` covers yet; None if they overlap it by over 1 s or under 2 s is left."""
    if sum(max(0.0, min(z, t[1]) - max(a, t[0])) for t in taken) > 1.0:
        return None
    a = max([a] + [t[1] for t in taken if t[0] < a < t[1]])
    z = min([z] + [t[0] for t in taken if a < t[0] < z])
    return (a, z) if z - a >= 2.0 else None


def looping(text):
    raw = text.encode("utf-8")
    return len(raw) >= 80 and len(raw) / len(zlib.compress(raw)) > 2.4  # Whisper's own repetition measure


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="output folder of transcribe.py")
    ap.add_argument("--redo", nargs=3, action="append", default=[], metavar=("START", "END", "LANG"),
                    help="decode this window again in one fixed language")
    ap.add_argument("--drop", nargs=2, action="append", default=[], metavar=("START", "END"),
                    help="delete the segments of this window (noise that was written down as speech)")
    ap.add_argument("--rescue", metavar="LANG",
                    help="decode every stretch that still reads like subtitle boilerplate again, in pieces cut several "
                         "ways (LANG: one code, or several separated by commas)")
    ap.add_argument("--replace", nargs=2, action="append", default=[], metavar=("OLD", "NEW"),
                    help="replace this exact text everywhere, in both files (a name whose right spelling you know)")
    ap.add_argument("--prompt", help="names and terms heard in the --redo windows, as a short sentence in their language")
    ap.add_argument("--context", action="store_true",
                    help="let each sentence build on the previous one (helps a garbled opening; can make an error repeat)")
    ap.add_argument("--no-vad", action="store_true", help="do not skip quiet parts (when the start of a speech is cut off)")
    ap.add_argument("--dry-run", action="store_true", help="only print what would change; write nothing")
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--compute-type")
    args = ap.parse_args()
    if not args.redo and not args.drop and not args.replace and not args.rescue:
        ap.error("give at least one --redo, --drop, --rescue or --replace")
    c.require_env()
    srt = os.path.join(args.folder, "transcript.srt")
    segs = c.read_srt(srt)
    starts = [s[0] for s in segs]

    def snap(t):  # transcript.txt shows whole seconds: move a bound onto the segment start it was read from
        t = c.tsec(t)
        near = min(starts, key=lambda s: abs(s - t), default=t)
        return near if abs(near - t) < 1 else t

    windows = [(snap(a), snap(z), c.parse_langs(l)[0]) for a, z, l in args.redo] + [(snap(a), snap(z), None) for a, z in args.drop]
    for a, z, _ in windows:
        if not a < z:
            sys.exit(f"FAILED window {c.hms(a)}-{c.hms(z)}: START must be before END")
    if not args.dry_run:
        shutil.copy(srt, os.path.join(args.folder, "transcript_before_fix.srt"))
    bad_re = c.boilerplate_re()
    if args.redo or args.rescue:
        audio = c.load_audio(os.path.join(args.folder, "audio.wav"))
        model = c.load_model(args.model, args.device, args.compute_type)

    def replace(a, z, tag, new, note=""):
        nonlocal segs
        old = [s for s in segs if a <= s[0] < z]
        segs = [s for s in segs if not a <= s[0] < z]
        for s in segs:
            if s[0] < a < s[1]:
                s[1] = a  # a kept segment that ran into the window now ends where the window starts
        segs = sorted(segs + new)
        print(f"--- {c.ts(a, '.')[:10]}-{c.ts(z, '.')[:10]} [{tag}] {len(old)} segment(s) -> {len(new)}{note}", flush=True)
        for kind, group in (("old", old), ("new", new)):
            for s in group:  # timestamps show where one language ends, to narrow the window on the next call
                warn = ""
                if kind == "new" and bad_re.search(s[2]):
                    warn = "   <-- reads like subtitle boilerplate: no real speech decoded here?"
                elif kind == "new" and args.prompt and s[2].strip(" .,").lower() in args.prompt.lower():
                    warn = "   <-- echo of --prompt, not speech: start the window where the speech starts"
                print(f"{kind} [{c.ts(s[0], '.')[:10]}] {s[2]}{warn}", flush=True)

    for a, z, lang in windows:
        new = []
        if lang:
            out = model.transcribe(audio[int(a * c.SR): int(z * c.SR)], language=lang, beam_size=5,
                                   vad_filter=not args.no_vad, condition_on_previous_text=args.context,
                                   initial_prompt=args.prompt)[0]
            new = [[a + s.start, min(a + s.end, z), s.text.strip()] for s in out if s.text.strip()]
        replace(a, z, lang or "drop", new)

    if args.rescue:
        kw = c.decode_options(model, c.parse_langs(args.rescue))
        runs, prev_bad = [], False  # stretches of adjacent boilerplate segments
        for s in segs:
            is_bad = bool(bad_re.search(s[2]))
            if is_bad and prev_bad and s[0] - runs[-1][1] <= 1.0:
                runs[-1][1] = s[1]
            elif is_bad:
                runs.append([s[0], s[1]])
            prev_bad = is_bad
        total = found = 0.0
        for a, z in runs:
            taken = []
            for length, first in CUTS:
                if z - a - sum(t[1] - t[0] for t in taken) < 3:
                    break
                for p in pieces(a, z, length, first):
                    part = free_part(*p, taken)
                    if not part:
                        continue
                    out = model.transcribe(audio[int(p[0] * c.SR): int(p[1] * c.SR)], beam_size=5, vad_filter=False,
                                           condition_on_previous_text=False, **kw)[0]
                    text = " ".join(s.text.strip() for s in out).strip()
                    if text and not bad_re.search(text) and not looping(text):
                        taken = sorted(taken + [[*part, text]])
            for i, t in enumerate(taken):  # a piece decoded a little into its neighbour repeats its words
                t[2] = c.trim_repeat(taken[i - 1][2] if i else "", t[2], taken[i + 1][2] if i + 1 < len(taken) else "")
            got = sum(t[1] - t[0] for t in taken)
            total, found = total + z - a, found + got
            replace(a, z, "rescue", taken, f", text for {got:.0f} of {z - a:.0f} s")
        print(f"--- rescue: text for {found / 60:.1f} of {total / 60:.1f} min in {len(runs)} stretch(es); "
              "the rest stays empty, list it as unclear", flush=True)
    for old, new in args.replace:  # after the windows, so freshly decoded text gets the corrections too
        n = sum(s[2].count(old) for s in segs)
        for s in segs:
            s[2] = s[2].replace(old, new)
        print(f"--- replace {old!r} -> {new!r}: {n} place(s)", flush=True)
    if args.dry_run:
        print("DRY RUN, nothing written", flush=True); return
    segs = c.write_transcript(args.folder, segs)
    print(f"FIX DONE {len(segs)} segments", flush=True)


if __name__ == "__main__":
    main()
