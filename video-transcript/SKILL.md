---
name: video-transcript
description: "Create an accurate, timestamped transcript (transcript.txt and transcript.srt) from a local video or audio file, offline, with faster-whisper (Whisper large-v3). Handles recordings that run for hours, recordings where two languages alternate (for example Vietnamese and English), and the usual Whisper failures: invented 'subscribe to the channel' lines, speech that comes out translated, garbled or missing passages. Use this skill whenever the user wants to transcribe a recording or asks for the transcript, script, subtitles or captions of a video, meeting, webinar, lecture, interview or voice file (in Vietnamese: 'transcript video', 'gỡ băng', 'chép lời', 'tạo phụ đề', 'chuyển giọng nói thành văn bản'). Also use it first when the user asks to summarize or write minutes of a recording that has no transcript yet ('tóm tắt video này', 'viết biên bản từ file ghi âm'): the transcript has to exist before the summary."
compatibility: "Needs a shell and Python 3.8+ (or uv). First use downloads about 2 GB of packages and a 3 GB speech model, so it needs internet once and about 6 GB of disk. Uses an NVIDIA GPU when there is one, otherwise the CPU (much slower). Developed and tested on Windows 11 with an RTX 3050 4 GB; the Linux and macOS code paths are untested."
---

# Video transcript

The goal is a transcript a person can quote from: every sentence in the language it was spoken in, timestamps that
lead to the right place in the recording, and an honest list of the passages that stayed unclear.

A speech model (Whisper large-v3, run locally through faster-whisper) does the listening. Your part is what the
model cannot do for itself: choose the right settings, read the result, and repair the places where it went wrong.
The model fails in a few known ways, and this skill has a check and a fix for each. Audio and text never leave the
machine.

## Files in this skill

`<skill>` means the folder that contains this SKILL.md. The scripts work from any current directory. Use absolute
paths, and quote paths that contain spaces.

| File | Use |
|---|---|
| `scripts/setup_env.py` | Creates the Python environment (once per machine) and prints its interpreter |
| `scripts/transcribe.py` | Video or audio file → `transcript.txt` and `transcript.srt` |
| `scripts/check_transcript.py` | Lists the places that need a look |
| `scripts/fix_segments.py` | Decodes chosen time windows again, deletes them, rescues the places that stay boilerplate, or replaces a misspelled name everywhere |
| `scripts/hallucination_patterns.txt` | Phrases the model invents over non-speech; add new ones as you meet them |
| `scripts/selftest.py` | Checks the script logic without model or audio; run it after changing a script or the patterns |
| `references/quality-guide.md` | Read when the check reports findings or the text looks wrong: each failure pattern with a real example and its fix |
| `references/troubleshooting.md` | Read when a command fails, hangs or is very slow |

Every script explains its options with `--help`. They report outcomes in plain status lines (`PYTHON=`, `LOG=`,
`DONE`, `FAILED`, `CHECK DONE`, `FIX DONE`), so you can tell what happened without parsing anything else.

## Workflow

### 1. Learn what is in the recording

Three facts decide the settings. Take them from the user's message, the file name and any material they gave
(slides, an agenda); ask only for what you cannot infer.

- **Languages spoken.** One language: `--lang vi`. Two that alternate, such as a Vietnamese event with English
  speakers: `--lang vi,en`. This setting matters most: with the wrong one, whole passages come out translated or
  as nonsense, and the run has to be repeated. `--lang auto` detects a single language from the first 30 seconds;
  use it only when you really cannot tell, and never for a mixed recording.
- **Names and terms**: speakers, organizations, the event title, technical words. You need them for `--prompt` and
  for checking spelling at the end.
- **Where the result goes**: a folder in the user's project or beside their other work, not a temp folder (temp
  folders get cleaned). Without `--out` the result goes to `./<file name>-transcript`.

### 2. Prepare the environment

```
python <skill>/scripts/setup_env.py
```

The last line is `PYTHON=<path>`. Run the other scripts with that interpreter; it is written `<py>` below. Run
this at the start of every task: when the environment exists it returns within a second, and it rebuilds an
environment that got damaged. If `python` is not a command, try `python3` or `py`.

The first run downloads about 2.3 GB of packages into `~/.cache/video-transcript/venv` (less without an NVIDIA
GPU), and the first transcription downloads the model (2.9 GB for large-v3) into the Hugging Face cache. Tell the
user before a download of that size starts. Later runs need no internet.

### 3. Pick the decoding mode

| Recording | Options | Why |
|---|---|---|
| Anything with two or more languages; anything recorded in a hall or meeting room; anything long | none (default) | Batched decoding: fast, and the sturdier mode on echoing or noisy sound. Segments are up to 30 s long |
| One language, one clear voice close to the microphone, short (a speech, a voice memo); or subtitles are the goal | `--sequential --context` | Sentence-sized segments, steadier punctuation and spelling. Slower. On echoing sound it writes boilerplate over whole 30-second windows, and over a long recording `--context` can make one error repeat |
| The same, with names or terms that must be spelled right | add `--prompt "..."` | One short sentence in the recording's language that contains them, e.g. `--prompt "AUN-QA (ASEAN University Network - Quality Assurance) awards ceremony."` |

When unsure, use the default. The sample in the next step settles it: if a `--sequential` sample prints a
`[repair]` line every 30 seconds, that mode does not suit this recording.

Leave `--prompt` out of a default (batched) run: in tests it fixed spellings but a few sentences at chunk borders
went missing. Fix names afterwards (step 7).

### 4. Try a two-minute sample

Skip this for a recording under about ten minutes: there the full run is the sample.

```
<py> <skill>/scripts/transcribe.py "<file>" --lang <codes> --clip 00:10:00 00:12:00 --out "<out>"
```

Choose two minutes where people talk; the first minutes of a recording are often music or waiting. Use the same
`--out` as for the full run: the audio is extracted only once, and the full run replaces the sample transcript.
Then:

- Read `<out>/transcript.txt`. Right language, sensible sentences? If not, change the settings now, while a rerun
  costs seconds.
- Read the speed in the `DONE` line (`speed 3.5x realtime`). It counts everything, loading included, so the whole
  file takes at most its length divided by that speed; long runs are usually faster. If the estimate is more than
  a few minutes, tell the user before you start: a long silent wait is what users complain about.

Without an NVIDIA GPU the default model is slow (measured figures are in `references/quality-guide.md`). Tell the
user the estimate and offer `--model large-v3-turbo` (several times faster, a little less accurate) or
`--model medium`. The choice between waiting and accuracy is theirs.

### 5. Transcribe the whole file

When the estimate fits comfortably inside the time your tool allows for one command, run it directly:

```
<py> <skill>/scripts/transcribe.py "<file>" --lang <codes> --out "<out>"
```

Otherwise add `--background`. The command then returns at once and prints `LOG=<out>/run.log`:

- Read the end of the log every few minutes. Progress lines show the position and, after the first minute, the
  time left.
- The run is over when the last line starts with `DONE` or `FAILED`.
- While the run is alive the log grows at least once a minute. Silent for three minutes without `DONE` or
  `FAILED` means the process died (the machine slept, the process was killed, a driver crashed). Run the same
  command again with `--resume` added: the finished part is kept. Do not add `--resume` to the first full run,
  or it would continue after the sample.
- `transcript.txt` is written as the run goes, so you can read the beginning early.

Near the end the script repairs by itself the places where the model wrote subtitle boilerplate, and prints a
`[repair]` line for each. Lines marked `REVIEW` are yours to finish in step 7.

Run one transcription at a time; two on the same GPU fight for its memory. If your platform has its own way of
running a long command in the background, that works as well, since the script behaves the same either way.

### 6. Check the result

```
<py> <skill>/scripts/check_transcript.py "<out>" --lang <codes>
```

Give `--lang` only for two or more languages; it then loads the model and listens for the language of every
segment. The report (also saved as `check_report.txt`) has these parts:

| Part | Meaning | What to do |
|---|---|---|
| `[boilerplate]` | Text that still reads like a subtitle sign-off ("thanks for watching", "đăng ký kênh") | Invented over music or applause: `--drop` it. Invented over speech (a meeting with people talking at once): `--redo` it, then `--rescue` what is left. Really said by a speaker (a vlog): keep it |
| `[repairs]` | Every place the automatic repair touched, with the text that stands there now | Read each one: right language, does it continue the sentence before it? `SPEECH MAY BE MISSING` means part of the window has no text: `--redo` the uncovered part |
| `[repeats]` | The same text several times in a row, or a phrase looping | `--redo` the window; `--drop` if it is noise |
| `[gaps]` | Half a minute or more without text | Usually a break, music or applause. Report the long ones to the user; where speech is likely (mid-talk), probe with a `--redo` dry run. For a short recording look closer with `--gap 10` |
| `[language timeline]` | Which language is spoken in which stretch | Compare with the text: each stretch should read in that language |
| `[language mismatch]` | Text in one language where the other is spoken: speech that came out translated, or a lost passage | `--redo` the window in the spoken language. Close probabilities (0.52 against 0.39) are a weak lead |

The findings are leads, not verdicts, and the script only finds patterns. So read the transcript yourself as
well: all of it when it is short; for a long one at least the listed places, the first and last minutes, every
language change in the timeline, and the start of each new speaker. The opening of a speech right after applause
or an introduction is where text is most often lost or garbled.

### 7. Repair

Probe with `--dry-run` first: it prints the old and the new text with timestamps and writes nothing.

```
<py> <skill>/scripts/fix_segments.py "<out>" --redo 00:23:58 00:24:37 vi --dry-run
```

- A window is `START END`, as printed in `transcript.txt`. Every segment that starts inside it is replaced. Use
  the timestamp of the first wrong segment as START and of the first good segment after it as END. A window that
  lies in a gap, with no segment starting inside it, only adds text: that is how a hole is filled.
- `--redo START END LANG` decodes the window again in one fixed language. Start plain, with nothing else: the
  sentence-level timestamps of the dry run show where speech starts and stops. Add `--no-vad` when text is still
  missing (its first timestamp is then the window START, so take the times as approximate). Add
  `--prompt "<greeting, names>" --context` last, for a garbled opening or for names.
- `--drop START END` deletes noise that was written down as speech.
- `--rescue LANG` takes no window. It is the last step for boilerplate that sits over real speech and survives
  `--redo`: it decodes every such place again in short pieces cut several ways and keeps the clean pieces. Run it
  after the `--redo` attempts and without `--dry-run`: it only replaces text that is certainly wrong, and a dry run
  takes as long as the real one (6 min 41 s for 8.5 minutes of boilerplate on the test laptop). Read what it wrote:
  pieces decoded without context come out choppy. What stays empty goes on the list as unclear.
- The script marks new text that is itself suspect: subtitle boilerplate again, or an echo of your `--prompt`.
  Both mean the window starts on non-speech or the prompt does more harm than good. Move START to where a dry run
  shows real speech, or drop the prompt, and try again.
- Run the command without `--dry-run` once the new text is clearly better. The previous version stays in
  `transcript_before_fix.srt`.

`references/quality-guide.md` walks through a real repair, including these traps.

**Know when to stop.** If two or three attempts do not give clearly better text, keep what is there and list the
passage as unclear. For a hole, where nothing is there yet, apply the wording on which two decodes agree, leave
out the parts on which they differ (often a name), and list the place as unclear. Do not write words the audio
did not give you: the user will quote this transcript, and a plausible invented sentence is worse than an honest
gap.

**Names and mis-heard words.** Correct them with `--replace`, which changes both files and keeps their encoding:

```
<py> <skill>/scripts/fix_segments.py "<out>" --replace "Bộ Giúp Đào Tạo" "Bộ Giáo dục và Đào tạo" --replace "học bỏng" "học bổng"
```

Use it for a name whose right spelling you know (from the user or their material), and for an ordinary word
that is plainly mis-heard: the written form makes no sense in its sentence and exactly one word fits both the
sound and the meaning. Anything less certain stays as heard and goes on the list for the user. Do not rephrase
sentences, and do not edit the files with other tools: several of them break the encoding or the line endings.

After repairs, run `check_transcript.py` once more.

### 8. Hand over

Give the user the two files, then say in plain words:

- the length of the recording and the languages found,
- what was repaired, and which passages stayed unclear, with timestamps,
- stretches without speech (breaks, music), from the gaps list,
- the words you corrected with `--replace`, the doubtful words you left as heard, and the names you could not
  verify.

Put these notes in your reply, not inside the transcript files. Then delete `<out>/audio.wav` (about 115 MB per
hour of recording).

If a summary or minutes come next, work only from the transcript, cite `[hh:mm]` positions, and carry uncertain
names forward as uncertain.

## Output files

| File | Content |
|---|---|
| `transcript.txt` | One line per segment: `[00:23:58] Kính thưa quý vị ...` |
| `transcript.srt` | The same segments as subtitles with millisecond timing |
| `transcript_raw.srt` | The first pass before any repair; the check compares against it |
| `transcript_before_fix.srt` | The version before the last `fix_segments.py` run |
| `check_report.txt` | The last check report |
| `run.log` | Output of a `--background` run |
| `audio.wav` | 16 kHz mono audio, reused by the check and fix scripts |

## Not covered

- **Who said what.** There are no speaker labels. Name a speaker only where the recording itself does (an
  introduction, a self-introduction), and say that it is inferred.
- **Online videos.** Download the file first (for example with yt-dlp), or use the platform's own captions when
  they are good enough.
- **Translation.** The transcript stays in the languages spoken. Translate afterwards, as a separate step.

## Notes for different agents

- This is a standard Agent Skill: the instructions are plain Markdown and the scripts are plain Python, so any
  agent that can read files and run shell commands can follow it. `README.md` lists the install folder for each
  platform.
- Tool time limits differ between agents. `--background` with `run.log` works everywhere: no single command
  has to stay open for the length of the job.
- On Windows the scripts run from PowerShell, cmd and Git Bash alike. In PowerShell a quoted program path needs
  `&` in front: `& "<py>" "<skill>\scripts\transcribe.py" "<file>" --lang vi`.
- In a sandbox without network access the first setup and the first model download fail. Ask the user to allow
  network access for that first run, or to run `setup_env.py` themselves.
- Without a shell this skill cannot run. Say so instead of guessing at a transcript.
