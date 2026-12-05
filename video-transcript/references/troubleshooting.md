# Troubleshooting

Read this when a command fails, hangs or is very slow. Find the symptom, apply the fix, run the same command
again.

## Setup

| Symptom | Cause | Fix |
|---|---|---|
| `python` is not a command | Different launcher name | Try `python3`, then `py` (Windows). With uv installed: `uv run --no-project python <skill>/scripts/setup_env.py` |
| `SETUP FAILED`, pip says "no matching distribution" for ctranslate2 or onnxruntime | The system Python is too new or too old for the ready-made packages | Install uv (https://docs.astral.sh/uv/); `setup_env.py` then uses its own Python 3.12. Or install Python 3.10-3.12 and run the setup with it |
| Setup stops on a network or proxy error | No route to the package index | Ask the user to allow network access for this one run, or to run `setup_env.py` themselves |
| `FAILED missing dependency` from another script | It was started with the system Python | Start it with the interpreter from the `PYTHON=` line |
| Worked before, now `ImportError ... (unknown location)` | Files of the environment were deleted, typically by a temp-folder cleaner | Run `setup_env.py` again; it tests the environment and rebuilds it. Never point `--dir` at a temp folder |
| The disk is small or the home folder is on a small drive | Default location is `~/.cache/video-transcript/venv` | `setup_env.py --dir <folder on another drive>`; the model location is set with the `HF_HOME` environment variable |

After editing a script or `hallucination_patterns.txt`, run `python <skill>/scripts/selftest.py`; it needs no
environment and prints `SELFTEST OK`.

Versions known to work together: Python 3.12, faster-whisper 1.2.1, ctranslate2 4.9.1, nvidia-cublas-cu12
12.9.2.10, nvidia-cudnn-cu12 9.28 and 9.29.

## Transcription

| Symptom | Cause | Fix |
|---|---|---|
| Output stops right after the `[model]` line, no `DONE`, no `FAILED`; or a message about `cudnn_ops64_9.dll` / `libcudnn` | The GPU libraries are missing or do not match; the process is killed before Python can report | `setup_env.py --recreate`. If it stays broken, add `--device cpu` to keep working |
| `CUDA out of memory`, or the run dies after some minutes on a small GPU | Too many chunks decoded together, or another program holds GPU memory | `--batch-size 4`, then `2`. Close other GPU programs. Use `--resume` to keep the finished part |
| `[model] ... on cpu` although the machine has an NVIDIA GPU | The setup did not see the GPU (`nvidia-smi` missing, or `--cpu` was used) | Check that `nvidia-smi` runs, then `setup_env.py --recreate` |
| Very slow | CPU mode, or a large model | See the speed step in SKILL.md; offer `--model large-v3-turbo` or `medium` |
| The model download fails or stalls | Hugging Face is unreachable | Run again: the download continues. `--model` also accepts a folder that already holds a converted faster-whisper model |
| `ffmpeg could not read the audio` | No audio track, a damaged file, or an unusual container | Play the file to confirm it has sound. Convert it yourself (`ffmpeg -i in.ext -vn -ac 1 -ar 16000 out.wav`) and pass `out.wav` |
| The wrong audio track was transcribed (interpreter channel, second language) | ffmpeg takes the default track | Extract the right one: `ffmpeg -i in.mkv -map 0:a:1 -ac 1 -ar 16000 track.wav`, then pass `track.wav` |
| `DONE 0 segments` | No speech was found | Check the file has sound and the right track; a `--clip` may have hit silence |
| A `--background` run stops when the command that started it returns | The agent's sandbox ends child processes | Use the platform's own background runner. Or run in the foreground with `--resume`, repeating the same command until the last line starts with `DONE`: each call continues where the previous one stopped |
| A background run must be stopped | | Windows: `taskkill /PID <pid> /T /F` (`/T` matters: the interpreter runs as a child process). Elsewhere: `kill <pid>`. The pid is in the `STARTED` line |
| `--resume` starts from the beginning | No `transcript.srt` in that `--out` folder | Give the same `--out` as the interrupted run |

## Reading the results

| Symptom | Cause | Fix |
|---|---|---|
| Vietnamese text shows as `Ä‘á»ƒ` or `�` | The file is UTF-8 and was read with another encoding, or a tool cut a line in the middle of a letter | Read as UTF-8. PowerShell: `Get-Content -Encoding utf8 transcript.txt` |
| After a hand edit the text is garbled, or every line ends differently | An editor or a command (`sed -i`, PowerShell `Set-Content`) rewrote the encoding or the line endings | Restore from `transcript_before_fix.srt` or run the transcription again; make corrections with `fix_segments.py --replace` |
| Gaps reported before and after a `--clip` sample | The check measures against the whole recording | Ignore them for a sample |
| Timestamps of a `--clip` run do not start at zero | Intended: they stay on the timeline of the whole file | |
| A whole stretch is in the wrong language | Wrong `--lang` | Run again with the right codes; for part of the file, `fix_segments.py --redo START END LANG` |

## Platforms

- **Windows**: tested (Windows 11, PowerShell and Git Bash, paths with spaces and Vietnamese letters).
- **Linux**: untested. The GPU libraries live inside the environment, and the scripts restart themselves once
  with `LD_LIBRARY_PATH` set to find them. If the GPU still fails, `--device cpu` works without them.
- **macOS**: untested. There is no NVIDIA GPU support, so it runs on the CPU; prefer `--model large-v3-turbo`.
