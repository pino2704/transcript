"""Quality report for a finished transcript. The findings are leads for a reader, not verdicts.

  python check_transcript.py out/talk-transcript
  python check_transcript.py out/hoi-thao --lang vi,en      # also checks the spoken language of every segment

Reports: text that still reads like subtitle boilerplate, what the automatic repair left in each place it touched,
repeated text (decoding loops), stretches without any text and, with two or more languages, the language timeline
plus segments whose text is not in the language that is spoken. Printed and saved to <folder>/check_report.txt.
"""
import argparse, os, sys, unicodedata, wave, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c

VI = set("ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ")  # letters only Vietnamese uses
SCRIPT = {"zh": ("CJK",), "ja": ("HIRAGANA", "KATAKANA"), "ko": ("HANGUL",), "th": ("THAI",), "ru": ("CYRILLIC",),
          "uk": ("CYRILLIC",), "ar": ("ARABIC",), "hi": ("DEVANAGARI",), "he": ("HEBREW",), "el": ("GREEK",)}


def text_lang(text, langs):
    """Which of `langs` the text is written in, judged by its characters alone; None when they cannot tell
    (two languages in the same script, such as English and French)."""
    letters = [ch for ch in text.lower() if ch.isalpha()]
    if not letters:
        return None
    marked, plain = {}, []
    for l in langs:
        if l == "vi":
            marked[l] = sum(ch in VI for ch in letters) / len(letters) / 0.06
        elif l in SCRIPT:
            marked[l] = sum(unicodedata.name(ch, "").startswith(SCRIPT[l]) for ch in letters) / len(letters) / 0.3
        else:
            plain.append(l)  # a Latin-script language without letters of its own
    hits = [l for l, v in marked.items() if v > 1]
    if len(hits) == 1:
        return hits[0]
    return plain[0] if not hits and len(plain) == 1 else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="output folder of transcribe.py")
    ap.add_argument("--lang", help="the languages spoken in the recording, e.g. 'vi,en': enables the language checks")
    ap.add_argument("--gap", type=float, default=30, help="report stretches without text of at least this many seconds (default 30)")
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--compute-type")
    args = ap.parse_args()
    c.require_env()
    segs = c.read_srt(os.path.join(args.folder, "transcript.srt"))
    wav = os.path.join(args.folder, "audio.wav")
    lines, issues = [], 0

    def say(s=""):
        print(s, flush=True); lines.append(s)

    def show(a, z, text, note=""):
        say(f"  {c.hms(a)}-{c.hms(z)} {note}{text[:110]}")

    say(f"{len(segs)} segments, last one ends at {c.hms(segs[-1][1]) if segs else '-'}")

    bad_re = c.boilerplate_re()
    found = [s for s in segs if bad_re.search(s[2])]
    say(f"\n[boilerplate] {len(found)} segment(s) read like subtitle boilerplate (invented over music/applause/silence)")
    for s in found:
        show(*s)
    issues += len(found)

    raw = os.path.join(args.folder, "transcript_raw.srt")
    fixed = [s for s in c.read_srt(raw) if bad_re.search(s[2])] if os.path.exists(raw) else []
    say(f"\n[repairs] {len(fixed)} place(s) where the first pass wrote boilerplate; what stands there now")
    for a, z, _ in fixed:
        now = [s for s in segs if s[0] < z and s[1] > a]
        covered = sum(min(s[1], z) - max(s[0], a) for s in now)
        thin = (z - a) - covered >= 10
        show(a, z, " ".join(s[2] for s in now) or "(nothing)",
             f"text for {covered:.0f} of {z - a:.0f} s{' <-- SPEECH MAY BE MISSING' if thin else ''}: ")
        issues += thin

    say("\n[repeats] the same text several times in a row, or one phrase looping inside a segment")
    n = 0
    i = 0
    while i < len(segs):
        j = i
        while j + 1 < len(segs) and segs[j + 1][2].lower() == segs[i][2].lower():
            j += 1
        raw = segs[i][2].encode("utf-8")
        if j - i >= 2:
            show(segs[i][0], segs[j][1], segs[i][2], f"x{j - i + 1} "); n += 1
        elif len(raw) >= 80 and len(raw) / len(zlib.compress(raw)) > 2.4:  # Whisper's own repetition measure
            show(*segs[i], "loop? "); n += 1
        i = j + 1
    say(f"  {n} found")
    issues += n

    total = segs[-1][1] if segs else 0
    if os.path.exists(wav):
        with wave.open(wav) as w:
            total = w.getnframes() / w.getframerate()
    say(f"\n[gaps] stretches of {args.gap:.0f} s or more without text (silence, music, a break - or missed speech)")
    edges = [0.0] + [t for s in segs for t in s[:2]] + [total]
    gaps = [(edges[k], edges[k + 1]) for k in range(0, len(edges), 2) if edges[k + 1] - edges[k] >= args.gap]
    for a, z in gaps:
        say(f"  {c.hms(a)}-{c.hms(z)} ({(z - a) / 60:.1f} min)")
    say(f"  {len(gaps)} found")

    langs = c.parse_langs(args.lang) if args.lang else []
    if len(langs) >= 2:
        if not os.path.exists(wav):
            sys.exit(f"FAILED {wav} is missing; the language checks need it (run transcribe.py again)")
        audio = c.load_audio(wav)
        model = c.load_model(args.model, args.device, args.compute_type)
        spoken, flagged = [], []
        for a, z, text in segs:
            lang = None
            if z - a >= 3:  # shorter clips are too little to judge; they inherit the language around them
                probs = dict(model.detect_language(audio[int(a * c.SR): int(min(z, a + 30) * c.SR)])[2])
                lang = max(langs, key=lambda l: probs.get(l, 0))
                written = text_lang(text, langs)
                if written and written != lang:
                    heard = " ".join(f"{l}={probs.get(l, 0):.2f}" for l in langs)  # close values = a weak lead
                    flagged.append((a, z, text, f"spoken {lang} ({heard}), written {written}: "))
            spoken.append(lang or (spoken[-1] if spoken else None))
        say("\n[language timeline] spoken language by stretch; the text of each stretch should be in that language")
        k = 0
        while k < len(segs):
            m = k
            while m + 1 < len(segs) and spoken[m + 1] == spoken[k]:
                m += 1
            say(f"  {c.hms(segs[k][0])}-{c.hms(segs[m][1])} {spoken[k] or '?'} ({m - k + 1} segments)")
            k = m + 1
        say(f"\n[language mismatch] {len(flagged)} segment(s) whose text is not in the spoken language "
            "(speech that came out translated, or garbled)")
        for f in flagged:
            show(*f[:3], f[3])
        issues += len(flagged)
        same = [l for l in langs if l != "vi" and l not in SCRIPT]
        if len(same) >= 2:
            say(f"  note: {', '.join(same)} share a script, so text in the wrong one of them is not found "
                "automatically; compare the text with the timeline above yourself")
    elif args.lang:
        say("\n[language] one language given: nothing to compare")

    say(f"\nCHECK DONE {issues} finding(s) to review, {len(gaps)} gap(s)")
    with open(os.path.join(args.folder, "check_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
