"""Decode parts of a finished transcript again, or delete them. Rewrites transcript.srt and transcript.txt.

  python fix_segments.py OUT --redo 00:23:35 00:29:20 vi
  python fix_segments.py OUT --redo 00:23:35 00:24:40 vi --prompt "Bộ Giáo dục và Đào tạo, Đại học X." --context --no-vad
  python fix_segments.py OUT --drop 02:38:14 02:38:20

  python fix_segments.py OUT --replace "học bỏng" "học bổng" --replace "Bộ Giúp Đào Tạo" "Bộ Giáo dục và Đào tạo"

A window is START END in seconds or hh:mm:ss, as printed in transcript.txt: every segment that starts inside it is
replaced. Use the timestamp of the first wrong segment as START and of the first good segment after it as END.
A window that lies in a gap, with no segment starting inside it, only adds text: that is how a hole is filled.
All options can be repeated; --dry-run prints the result without writing. The previous version is kept as
transcript_before_fix.srt.
"""
import argparse, os, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="output folder of transcribe.py")
    ap.add_argument("--redo", nargs=3, action="append", default=[], metavar=("START", "END", "LANG"),
                    help="decode this window again in one fixed language")
    ap.add_argument("--drop", nargs=2, action="append", default=[], metavar=("START", "END"),
                    help="delete the segments of this window (noise that was written down as speech)")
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
    if not args.redo and not args.drop and not args.replace:
        ap.error("give at least one --redo, --drop or --replace")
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
    if args.redo:
        audio = c.load_audio(os.path.join(args.folder, "audio.wav"))
        model = c.load_model(args.model, args.device, args.compute_type)
    for a, z, lang in windows:
        new = []
        if lang:
            out = model.transcribe(audio[int(a * c.SR): int(z * c.SR)], language=lang, beam_size=5,
                                   vad_filter=not args.no_vad, condition_on_previous_text=args.context,
                                   initial_prompt=args.prompt)[0]
            new = [[a + s.start, min(a + s.end, z), s.text.strip()] for s in out if s.text.strip()]
        old = [s for s in segs if a <= s[0] < z]
        segs = [s for s in segs if not a <= s[0] < z]
        for s in segs:
            if s[0] < a < s[1]:
                s[1] = a  # a kept segment that ran into the window now ends where the window starts
        segs += new
        print(f"--- {c.ts(a, '.')[:10]}-{c.ts(z, '.')[:10]} [{lang or 'drop'}] {len(old)} segment(s) -> {len(new)}", flush=True)
        for tag, group in (("old", old), ("new", new)):
            for s in group:  # timestamps show where one language ends, to narrow the window on the next call
                warn = ""
                if tag == "new" and bad_re.search(s[2]):
                    warn = "   <-- reads like subtitle boilerplate: no real speech decoded here?"
                elif tag == "new" and args.prompt and s[2].strip(" .,").lower() in args.prompt.lower():
                    warn = "   <-- echo of --prompt, not speech: start the window where the speech starts"
                print(f"{tag} [{c.ts(s[0], '.')[:10]}] {s[2]}{warn}", flush=True)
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
