# Quality guide

Read this when `check_transcript.py` reports findings or the text looks wrong. All examples come from real runs:
a 3 h 47 min university forum in Vietnamese and English, a 4-minute English speech, and a 91-minute Vietnamese
meeting recorded in a small room. Names of people and
places in them are replaced by placeholders ("Nguyễn Văn A", "Đại học X").

Contents

1. Why the model fails the way it does
2. Failure patterns and their fixes
3. A repair, step by step
4. The decoding modes compared
5. Measured speed
6. Prompts
7. Language codes

## 1. Why the model fails the way it does

Whisper works on windows of up to 30 seconds and always writes something that looks like a subtitle. Three
consequences explain almost every problem:

- It was trained on subtitled online videos. Over music, applause or silence it writes what such videos usually
  contain at those moments: "Thanks for watching", "Hãy đăng ký kênh". It reads well, and nobody said it.
- It can translate. If it misjudges the language of a window, it writes fluent text in the wrong language, with
  the meaning roughly kept. This is the hardest error to see, because the text looks fine.
- Each window is decoded mostly on its own. Words at the edges of a window, and above all the first sentence
  after applause or a change of speaker, are the ones that get lost or garbled.

So the transcript is weakest exactly where the recording changes: speaker changes, language changes, applause,
breaks. Read those places first.

## 2. Failure patterns and their fixes

### Invented boilerplate

```
[00:26:04] Hãy đăng ký kênh để ủng hộ kênh của mình nhé!
```

This appeared in the middle of a ministry official's speech, in place of 26 seconds of what he said. On such
audio the model sits on a knife edge: the same speech, cut half a second differently, comes out right. So
`transcribe.py` finds these lines with `scripts/hallucination_patterns.txt` and decodes each one again on its own,
with several cuts, keeping the result that fills most of the window with clean text. It prints one `[repair]`
line per place. From a real run:

```
[repair] 00:04:04-00:04:30 'Hãy đăng ký kênh để ủng hộ kênh của mình nhé!' -> 'kết quả thực chất, đòi hỏi những chính sách ...'
```

The line has four forms:

| Form | Meaning | What to do |
|---|---|---|
| `'old' -> 'new'` | Real words came out and fill at least half of the window | Read the place all the same: the repair cannot hear, it only prefers clean text |
| `REVIEW: only N s of M s got text` | Part of the window is still empty | `--redo` the empty part, dry run first |
| `REVIEW: kept, still reads as boilerplate` | The same text came out every time, so someone may really have said it | A vlogger does say "subscribe to my channel"; a minister at a forum does not. `--drop` the invented ones. In a meeting with people talking at once it is usually invented over real speech: see "Boilerplate that will not go away" below |
| `dropped, no speech there` | Voice detection found no speech in the window | Nothing |

`check_transcript.py` lists the same places under `[repairs]` with the text that stands there now, so nothing
depends on having read the log. In the same real run, a second place came out as:

```
[repairs] 2 place(s) where the first pass wrote boilerplate; what stands there now
  00:06:56-00:07:32 text for 26 of 36 s <-- SPEECH MAY BE MISSING: một bước nữa về nâng cao chất lượng đào tạo ...
```

The 26 seconds were the end of the Vietnamese speech. The 10 seconds without text held the announcer's English
thank-you to the speaker; `--redo 00:07:22 00:07:32 en --no-vad` filled it in (`0 segment(s) -> 1`).

Not every invented line matches a pattern. During a break the same recording produced:

```
[02:38:14] Part 3, where he meets Shelby. Thank you.
```

A line that has nothing to do with the event, standing alone inside a long gap, is noise: `--drop` it. When you
meet a new recurring phrase, add it to `hallucination_patterns.txt`.

### Boilerplate that will not go away

The 91-minute meeting, recorded on one device in a small room with several people often talking at once, is the
hardest case met so far. After the automatic repair 39 places, 15 minutes in all, still read as boilerplate
(`REVIEW: kept`), yet a spectrogram showed voice there. What did not help: `--no-vad`, a prompt with `--context`,
loudness normalization, and voice detection, which marked speech nearly everywhere, good stretches included.

What helped is decoding each place in short pieces (6 to 15 s) cut at several offsets and keeping the pieces that
come out clean. Every piece sits on its own knife edge, so ten cuts give ten chances. `fix_segments.py --rescue
LANG` does this for every place that still reads as boilerplate. On the first 30 minutes of the meeting (21
places, 8.5 minutes), text recovered:

| Repair | Text recovered |
|---|---|
| `--redo` of each window | 5.5 min |
| `--rescue` alone | 5.3 min |
| `--redo`, then the piece decoding on what was left | 7.2 min |

So `--redo` first, `--rescue` last. Over the whole meeting the pieces recovered 7.8 of the 15 minutes; the rest
went to the user as unclear gaps. The pieces are decoded without context, so their text is choppier than the rest
and needs the same careful reading as any repair.

### Speech in the wrong language

Seen in two forms: 30 seconds of Vietnamese speech written as an English paraphrase, and accented English
detected as Malay and written in Malay. The second form is prevented by `--lang vi,en`, which lets the language
detection answer only with the languages you list. The first form still happens now and then;
`check_transcript.py --lang vi,en` finds it by listening to each segment and comparing with the text:

```
[language mismatch] 1 segment(s) whose text is not in the spoken language
  00:23:28-00:24:05 spoken vi (vi=0.71 en=0.21), written en: Director General of the Department of Higher ...
```

A flag means one of two things: the speech was translated (fix: `--redo START END vi`), or, as in this real
case, the segment holds a correct sentence in one language followed by speech in the other language that was
lost (fix: section 3). Read the text to tell which.

Probabilities that are close usually mean mixed audio, such as a sentence in one language followed by applause.
After the repair in section 3 the same English sentence was still flagged, now with `vi=0.52 en=0.39`: a weak
lead, and the text was right.

For two languages in the same script (English and French), the script cannot tell which one the text is written
in. It still prints the language timeline; compare the text with it yourself.

### Lost or garbled opening

```
[00:23:28] Director General of the Department of Higher Education, Ministry of Education and Training,
           to deliver the directing speech, please join us to warmly welcome.
[00:24:05] Quý vị lãnh đạo của các trường đại học, lời đầu tiên cũng cho phép tôi chuyển lời chúc mừng của
           Bộ trưởng Nguyễn Văn A, Bộ trưởng Bộ Giúp Đào Tạo, ...
```

The announcer's English sentence ends near 00:23:36, then comes applause, then the speaker starts. The greeting
("Kính thưa tiến sĩ ..., giáo sư ...") is missing, and names are wrong ("Bộ Giúp Đào Tạo" for "Bộ Giáo dục và Đào
tạo"). Signs to look for: a segment much longer than its text needs, a speech that begins mid-sentence, a language
mismatch flag on the segment before. The fix is in section 3.

### Echo of the prompt

With `--prompt`, the model sometimes writes the prompt itself over non-speech audio:

```
new [00:23:28.5] Bộ Giáo dục và Đào tạo, Bộ trưởng Nguyễn Văn A, Đại học X.   <-- echo of --prompt, not speech
```

`fix_segments.py` marks this. Move START to where real speech begins and run again.

### Repeats

The same sentence several times in a row, or one phrase looping inside a segment. `--redo` the window; if the
audio there is noise, `--drop` it. This is rare in the default mode and more likely with `--context` on long
recordings, which is why `--context` is recommended only for short ones.

### Wrong names and terms

The model spells what it hears: "AUMQA" for AUN-QA, "Bộ Giúp Đào Tạo" for Bộ Giáo dục và
Đào tạo, and ordinary words too ("học bỏng" for học bổng). Fixes:

1. A name whose correct spelling you know for certain, or a word that is plainly mis-heard:
   `fix_segments.py OUT --replace "Bộ Giúp Đào Tạo" "Bộ Giáo dục và Đào tạo"`. It changes both files and reports the number of places.
2. A short, clean recording: run it with `--sequential --context --prompt "<sentence with the names>"`.
3. One passage full of names: `--redo` its window with `--prompt`.

Names you cannot verify stay as heard. List them for the user instead of guessing.

### Sentences missing at chunk borders

In the default (batched) mode with `--prompt`, a test lost two sentences at the start of chunks. Without the
prompt they were there. Hence the advice: no `--prompt` in a batched first pass.

## 3. A repair, step by step

The garbled opening from section 2, in the folder `out`.

**First try: decode the flagged segment in Vietnamese.**

```
<py> fix_segments.py out --redo 00:23:28 00:24:05 vi --dry-run
old [00:23:28.5] Director General of the Department of Higher Education, ...
new [00:23:28.5] Hãy đăng ký kênh để ủng hộ kênh của mình nhé.   <-- reads like subtitle boilerplate
```

Worse than before: the window starts on English speech and applause, and forced into Vietnamese the model
invents. Nothing was written, thanks to `--dry-run`.

**Second try: give it context and a prompt, and extend the window into the speech.**

```
<py> fix_segments.py out --redo 00:23:28 00:24:40 vi --context --no-vad --dry-run \
     --prompt "Kính thưa quý vị đại biểu, Bộ Giáo dục và Đào tạo, Bộ trưởng Nguyễn Văn A, Đại học X."
new [00:23:28.5] Bộ Giáo dục và Đào tạo, Bộ trưởng Nguyễn Văn A, Đại học X.   <-- echo of --prompt, not speech
new [00:23:58.5] Thưa tiến sĩ Trần Thị B, giáo sư Lê Văn C, giáo sư John D, quý vị lãnh đạo ...
new [00:24:08.0] Lời đầu tiên cũng cho phép tôi chuyển lời chúc mừng của Bộ trưởng Nguyễn Văn A, Bộ trưởng
                 Bộ Giáo dục và Đào tạo,
```

The missing greeting appears at 00:23:58 and the ministry's name is now right. The first line is a prompt echo,
and the dry run would also have overwritten the announcer's correct English sentence.

**Third try: start the window where the speech starts, end it at the first good segment, and apply.**

```
<py> fix_segments.py out --redo 00:23:58 00:24:37 vi --context --no-vad \
     --prompt "Kính thưa quý vị đại biểu, Bộ Giáo dục và Đào tạo, Bộ trưởng Nguyễn Văn A, Đại học X."
--- 00:23:58-00:24:37 [vi] 1 segment(s) -> 6
FIX DONE 25 segments
```

Result:

```
[00:23:28] Director General of the Department of Higher Education, ... please join us to warmly welcome.
[00:23:58] Kính thưa tiến sĩ Trần Thị B, giáo sư Lê Văn C, giáo sư John D, quý vị lãnh đạo của các
           trường đại học.
[00:24:08] Lời đầu tiên cũng cho phép tôi chuyển lời chúc mừng của Bộ trưởng Nguyễn Văn A, Bộ trưởng Bộ Giáo
           dục và Đào tạo,
```

The English segment stayed because it starts before the window; it now ends where the window begins. The
personal names in the greeting were still spelled as heard, not as the event's programme writes them. Correcting
them needs that programme; until then they go on the list of unverified names for the user.

The method in general: dry run, read the timestamps of the new text, narrow the window to real speech, apply.

When the window holds real speech from its first second, begin with the plainest probe, `--redo START END LANG
--dry-run` and nothing else. It gives sentence-level timestamps without the risks of a prompt. Reach for
`--no-vad`, then `--prompt` and `--context`, only when the plain probe leaves text missing.

## 4. The decoding modes compared

The same 3 min 52 s English speech, large-v3, on an RTX 3050 (4 GB):

| Options | Segments | Observed |
|---|---|---|
| default | 8, about 28 s each | First words of the recording lost; "AUMQA", "AUHUA" for AUN-QA; one chunk without punctuation; "to land universities" for "to rank universities" |
| default + `--prompt` | 8 | AUN-QA mostly right; two sentences at chunk borders missing |
| `--sequential` + `--prompt` | 22, sentence-sized | A 45-second stretch without punctuation or capitals; "equality and assurance" for "quality assurance" |
| `--sequential --context` + `--prompt` | 30, sentence-sized | Clean punctuation, AUN-QA right throughout. The best of the four |

That speech was one clear voice at a lectern microphone. The opposite case, two minutes of a Vietnamese speech
in an echoing hall, with `--lang vi,en --sequential --context`:

```
00:03:00 --> 00:03:29   Hãy đăng ký kênh để ủng hộ kênh của mình nhé!
00:03:30 --> 00:03:59   Hãy đăng ký kênh để ủng hộ kênh của mình nhé!
00:04:00 --> 00:04:29   Hãy đăng ký kênh để ủng hộ kênh của mình nhé!
00:04:30 --> 00:04:59   Hãy đăng ký kênh để ủng hộ kênh của mình nhé!
```

Every 30-second window of the first pass was boilerplate. The repair pass decoded all four again, so the run
took 1 min 13 s for two minutes of audio and every sentence of the result rests on a repair. The default mode had
one such line in the same two minutes. So: `--sequential --context` for a clear single voice, the default for
halls, meeting rooms and mixed languages, and a sample whenever you are not sure.

## 5. Measured speed

One laptop (RTX 3050 with 4 GB, 16-thread Intel CPU), large-v3; times include loading the model:

| Run | Audio | Time |
|---|---|---|
| GPU, default | 3 min 52 s | 23 s |
| GPU, `--sequential --context` | 3 min 52 s | 37 s |
| GPU, default, two languages, two places repaired | 9 min | 2 min 2 s |
| GPU, default, two languages | 30 min | 2 min 47 s |
| GPU, default, meeting with many repairs | 91 min | 24 min 38 s |
| GPU, `fix_segments.py --rescue`, 21 places (8.5 min of boilerplate) | 30 min | 6 min 41 s |
| CPU only, default | 2 min | 1 min 17 s |

The longer the file, the less the fixed costs count: the 30-minute run came out at about 11 times real time
overall, the 9-minute one at 4.4 times. Other machines differ a lot, which is why step 4 of the workflow measures
a sample instead of trusting a table.

Models, fastest last: `large-v3` (default, most accurate), `large-v3-turbo`, `medium`, `small`. The smaller
ones lose accuracy mainly outside English.

## 6. Prompts

`--prompt` is not an instruction to the model. It is text the model treats as what was said just before, so it
continues in the same style and prefers the spellings it sees there. Therefore:

- write it in the language of the recording (or of the window you redo);
- make it one or two natural sentences that contain the names and terms: `"Hội thảo Chuyển đổi số trong giáo dục
  đại học 2026 tại Đại học X, với Bộ Giáo dục và Đào tạo."`;
- keep it short; a long list of names invites the echo described above;
- for the opening of a speech, start it the way such a speech starts ("Kính thưa quý vị đại biểu, ...").

## 7. Language codes

Common ones: `vi` Vietnamese, `en` English, `zh` Chinese, `ja` Japanese, `ko` Korean, `th` Thai, `fr` French,
`de` German, `es` Spanish, `ru` Russian, `id` Indonesian, `ms` Malay, `hi` Hindi, `ar` Arabic. An unknown code
makes the scripts stop with a message, so a typo cannot waste a run.

List only languages that are really spoken for more than a sentence. A single foreign phrase inside a
Vietnamese talk does not make the recording bilingual, and every extra language is one more way to misjudge a
window.
