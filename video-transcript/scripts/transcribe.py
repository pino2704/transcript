"""Video or audio file -> timestamped transcript (transcript.txt + transcript.srt), offline, with faster-whisper.

  python transcribe.py talk.mp4 --lang en
  python transcribe.py talk.mp4 --lang en --clip 0 120            # 2-minute sample: speed and sanity check
  python transcribe.py "hoi thao.mp4" --lang vi,en --out out/hoi-thao --background

Written to --out: transcript.txt ([hh:mm:ss] text), transcript.srt, transcript_raw.srt (first pass, untouched),
audio.wav (reused by check_transcript.py and fix_segments.py) and, with --background, run.log.
The last output line starts with DONE or FAILED.
"""
import argparse, os, shutil, subprocess, sys, threading, time, traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # also works under python -I / -P
import _common as c


def heartbeat():  # a watcher can tell a slow run from a dead one: the output grows at least once a minute
    while True:
        time.sleep(60)
        print(f"[alive] {time.strftime('%H:%M:%S')}", flush=True)


def run(args, src, out):
    t0 = time.time()
    langs = c.parse_langs(args.lang)
    full = c.load_audio(c.extract_audio(src, out))
    total = len(full) / c.SR
    print(f"[audio] {c.hms(total)} long", flush=True)
    start, end = (c.tsec(args.clip[0]), min(c.tsec(args.clip[1]), total)) if args.clip else (0.0, total)
    srt, txt = os.path.join(out, "transcript.srt"), os.path.join(out, "transcript.txt")
    segs = c.read_srt(srt) if args.resume and os.path.exists(srt) else []
    if segs:
        start = max(start, segs[-1][1])
        print(f"[resume] {len(segs)} segments kept, continuing at {c.hms(start)}", flush=True)
    if end - start < 1 and not segs:
        sys.exit(f"nothing to transcribe between {c.hms(start)} and {c.hms(end)}")

    model = c.load_model(args.model, args.device, args.compute_type)
    lang_opts = c.decode_options(model, langs)
    detected = None
    if end - start >= 1:
        # by default every chunk is decoded on its own: carried-over text can make one mistake repeat for minutes
        opts = dict(beam_size=5, condition_on_previous_text=args.context, initial_prompt=args.prompt, **lang_opts)
        audio = full[int(start * c.SR): int(end * c.SR)]
        if args.sequential:
            segments, info = model.transcribe(audio, vad_filter=True, **opts)
        else:
            from faster_whisper import BatchedInferencePipeline
            segments, info = BatchedInferencePipeline(model).transcribe(audio, batch_size=args.batch_size, **opts)
        detected = info.language
        if langs == ["auto"]:
            print(f"[language] detected {info.language} (p={info.language_probability:.2f})", flush=True)
        mode = "a" if segs else "w"
        with open(srt, mode, encoding="utf-8") as f_srt, open(txt, mode, encoding="utf-8") as f_txt:
            t1 = last = time.time()
            for seg in segments:
                text = seg.text.strip()
                if not text:
                    continue
                s = [start + seg.start, start + seg.end, text]
                segs.append(s)
                f_srt.write(c.srt_block(len(segs), *s)); f_txt.write(c.txt_line(*s))
                f_srt.flush(); f_txt.flush()  # the files are readable while the run goes on, and --resume can use them
                if time.time() - last >= 15:
                    last = time.time()
                    eta = ""
                    if last - t1 >= 60:  # earlier the warm-up dominates and the estimate is several times too long
                        speed = (s[1] - start) / (last - t1)
                        eta = f" | {speed:.1f}x realtime so far | about {c.hms((end - s[1]) / speed)} left"
                    print(f"[progress] {c.hms(s[1])} / {c.hms(end)}{eta}", flush=True)
    shutil.copy(srt, os.path.join(out, "transcript_raw.srt"))

    # Second pass: segments that read like subtitle boilerplate are decoded again, alone and sentence by sentence.
    # On such audio the model sits on a knife edge: the same speech cut slightly differently often comes out right.
    # So several cuts are tried, and the one that fills most of the window with clean text wins. The language is
    # left to the model as in the first pass: forcing each language in turn gets fluent translations accepted.
    bad_re = c.boilerplate_re()
    kw = lang_opts or ({"language": detected} if detected else {})
    replaced = partly = dropped = kept = 0
    final = []
    for i, (a, z, old) in enumerate(segs):
        if not bad_re.search(old):
            final.append([a, z, old]); continue
        before = segs[i - 1] if i else [0.0, 0.0, ""]
        after = segs[i + 1] if i + 1 < len(segs) else [total, total, ""]
        best, covered, speech = [], 0.0, False
        for pad, vad in ((0.5, True), (0.0, True), (1.0, True), (0.5, False), (0.0, False)):
            if not vad and not speech:
                break  # voice detection found nothing to decode; without it the model would only invent
            a0, z1 = max(0.0, a - pad), min(total, z + pad)
            got = [[a0 + s.start, a0 + s.end, s.text.strip()] for s in
                   model.transcribe(full[int(a0 * c.SR): int(z1 * c.SR)], beam_size=5, vad_filter=vad,
                                    condition_on_previous_text=False, **kw)[0] if s.text.strip()]
            speech = speech or bool(got)
            clean = [g for g in got if not bad_re.search(g[2])]
            cov = sum(g[1] - g[0] for g in clean)
            if cov > covered:
                best, covered = clean, cov
            if covered >= 0.5 * (z - a):
                break
        if best:  # the padded clip reaches into the neighbours: no overlapping times, no words written twice
            best[0][2] = c.trim_repeat(before[2], best[0][2], "")
            best[-1][2] = c.trim_repeat("", best[-1][2], after[2])
            for g in best:
                g[0], g[1] = max(g[0], min(a, before[1])), min(g[1], max(z, after[0]))
        where = f"{c.hms(a)}-{c.hms(z)}"
        if covered >= 0.5 * (z - a):
            replaced += 1; final.extend(best)
            print(f"[repair] {where} {old[:50]!r} -> {' '.join(g[2] for g in best)[:120]!r}", flush=True)
        elif best:
            partly += 1; final.extend(best)
            print(f"[repair] {where} REVIEW: only {covered:.0f} s of {z - a:.0f} s got text, speech may be missing: "
                  f"{old[:50]!r} -> {' '.join(g[2] for g in best)[:120]!r}", flush=True)
        elif speech:  # the same text every time: it may really have been said, so a reader decides
            kept += 1; final.append([a, z, old])
            print(f"[repair] {where} REVIEW: kept, still reads as boilerplate: {old[:80]!r}", flush=True)
        else:
            dropped += 1
            print(f"[repair] {where} dropped, no speech there: {old[:80]!r}", flush=True)
    final = c.write_transcript(out, final)
    took = time.time() - t0
    # speed counts everything (loading, repairs), so "length / speed" is an upper bound for a longer file
    print(f"DONE {len(final)} segments | audio {c.hms(end - start)} | elapsed {c.hms(took)} | "
          f"speed {(end - start) / took:.1f}x realtime | boilerplate: {replaced} replaced, {partly} partly, "
          f"{dropped} dropped, {kept} kept | {out}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="video or audio file")
    ap.add_argument("--out", help="output folder (default: ./<input name>-transcript)")
    ap.add_argument("--lang", default="auto",
                    help="one code ('vi'), the languages that alternate in the recording ('vi,en'), or 'auto' "
                         "(one language, detected from the first 30 s). Default: auto")
    ap.add_argument("--model", default="large-v3", help="faster-whisper model (default: large-v3)")
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--compute-type", help="default: int8_float16 on GPU (fits 4 GB), int8 on CPU")
    ap.add_argument("--batch-size", type=int, default=8, help="chunks decoded together (default 8; lower it when the GPU runs out of memory)")
    ap.add_argument("--prompt", help="names and terms heard in the recording, as a short sentence in its language")
    ap.add_argument("--sequential", action="store_true",
                    help="decode sentence by sentence: shorter segments (better subtitles), several times slower")
    ap.add_argument("--context", action="store_true",
                    help="with --sequential: each sentence builds on the previous one. Steadier punctuation and "
                         "spelling on a short single-speaker recording; on long ones an error can repeat")
    ap.add_argument("--clip", nargs=2, metavar=("START", "END"),
                    help="only this part, in seconds or hh:mm:ss; timestamps stay on the timeline of the whole file")
    ap.add_argument("--resume", action="store_true", help="continue an interrupted run in the same --out folder")
    ap.add_argument("--background", action="store_true",
                    help="start detached, write the output to <out>/run.log and return at once")
    args = ap.parse_args()
    if args.context and not args.sequential:
        ap.error("--context needs --sequential")
    c.require_env()
    src = os.path.abspath(args.input)
    if not os.path.isfile(src):
        sys.exit(f"FAILED input file not found: {src}")
    out = os.path.abspath(args.out or os.path.splitext(os.path.basename(src))[0] + "-transcript")
    os.makedirs(out, exist_ok=True)

    if args.background:
        log = os.path.join(out, "run.log")
        cmd = [sys.executable] + [a for a in sys.argv if a != "--background"]
        how = (dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt"
               else dict(start_new_session=True))
        with open(log, "a" if args.resume else "w", encoding="utf-8") as f:
            p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **how)
        print(f"STARTED pid {p.pid}\nLOG={log}\nFinished when the last line of the log starts with DONE or FAILED. "
              "The log grows at least once a minute while the run is alive.")
        return

    threading.Thread(target=heartbeat, daemon=True).start()
    try:
        run(args, src, out)
    except SystemExit as e:
        if e.code:
            print(f"FAILED {e.code}", flush=True); sys.exit(1)
    except Exception as e:
        traceback.print_exc()
        print(f"FAILED {type(e).__name__}: {e}", flush=True); sys.exit(1)


if __name__ == "__main__":
    main()
