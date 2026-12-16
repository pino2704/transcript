# video-transcript

Skill cho các AI agent (Claude Code, Codex, Antigravity, Kiro…) để tạo transcript có mốc thời gian từ một file
video hoặc ghi âm trên máy. Chạy hoàn toàn trên máy bằng faster-whisper (mô hình Whisper large-v3), không gửi âm
thanh đi đâu.

File này dành cho người cài đặt. Agent đọc `SKILL.md`.

## Skill làm được gì

- Tạo `transcript.txt` (mỗi dòng dạng `[00:23:58] nội dung`) và `transcript.srt` (phụ đề).
- Xử lý bản ghi dài nhiều giờ, có thể chạy nền và chạy tiếp nếu bị ngắt giữa chừng.
- Xử lý bản ghi xen kẽ hai ngôn ngữ, ví dụ hội thảo tiếng Việt có diễn giả nói tiếng Anh.
- Tự tìm và sửa các lỗi quen thuộc của Whisper: câu bịa kiểu "Hãy đăng ký kênh…", đoạn nói tiếng Việt bị viết
  thành tiếng Anh, đoạn mở đầu bài phát biểu bị mất chữ.

Chưa làm: gắn tên người nói cho từng câu, tải video từ mạng, dịch.

## Yêu cầu

- Python 3.8 trở lên, hoặc [uv](https://docs.astral.sh/uv/). Nếu Python trên máy quá mới (ví dụ 3.14) thì nên
  cài uv; skill sẽ tự dùng Python 3.12 qua uv.
- Lần đầu cần mạng để tải khoảng 2 GB thư viện và 3 GB mô hình; cần khoảng 6 GB ổ đĩa.
- Có card NVIDIA thì nhanh hơn nhiều. Không có vẫn chạy được bằng CPU.
- Không cần cài ffmpeg riêng (skill mang theo bản đi kèm; nếu máy đã có ffmpeg thì dùng bản của máy).

Đã thử trên Windows 11 với RTX 3050 4 GB. Linux và macOS chưa được thử.

## Cài đặt

Chép nguyên thư mục `video-transcript` vào thư mục skill của nền tảng bạn dùng. Tên thư mục phải giữ đúng là
`video-transcript`, vì chuẩn Agent Skills yêu cầu tên thư mục trùng với `name` trong `SKILL.md`.

| Nền tảng | Dùng cho mọi dự án | Chỉ một dự án |
|---|---|---|
| Claude Code | `~/.claude/skills/video-transcript/` | `<dự án>/.claude/skills/video-transcript/` |
| Codex | `~/.agents/skills/video-transcript/` | `<dự án>/.agents/skills/video-transcript/` |
| Antigravity | `~/.gemini/config/skills/video-transcript/` | `<dự án>/.agents/skills/video-transcript/` |
| Kiro | `~/.kiro/skills/video-transcript/` | `<dự án>/.kiro/skills/video-transcript/` |

`~` là thư mục người dùng, trên Windows là `C:\Users\<tên>`. Thư mục `<dự án>/.agents/skills/` được cả Codex,
Antigravity và Kiro CLI (từ bản 3.7.1) đọc, nên một bản chép ở đó dùng chung được cho cả ba.

Các đường dẫn trên lấy từ tài liệu chính thức của từng nền tảng, tra ngày 05/12/2026. Nền tảng có thể đổi đường
dẫn ở bản mới; nếu agent không thấy skill, hãy xem lại tài liệu:
[Claude Code](https://code.claude.com/docs/en/skills),
[Codex](https://developers.openai.com/codex/skills),
[Antigravity](https://antigravity.google/docs/skills),
[Kiro](https://kiro.dev/docs/skills/),
[chuẩn Agent Skills](https://agentskills.io/specification).

Ví dụ chép cho Claude Code trên Windows (PowerShell):

```powershell
Copy-Item -Recurse .\video-transcript "$HOME\.claude\skills\video-transcript"
```

Trên macOS hoặc Linux:

```bash
cp -r video-transcript ~/.claude/skills/video-transcript
```

### Nền tảng chưa hỗ trợ skill

Đặt thư mục ở đâu cũng được, rồi thêm một dòng vào file hướng dẫn của agent (`AGENTS.md`, `GEMINI.md`,
`.cursorrules`…):

```
Khi cần tạo transcript, phụ đề hoặc tóm tắt từ file video/ghi âm, hãy đọc và làm theo
<đường dẫn>/video-transcript/SKILL.md
```

## Cách dùng

Sau khi cài, chỉ cần nói yêu cầu như bình thường. Agent tự chọn skill dựa vào phần `description`:

> Tạo transcript cho video `D:\Videos\hoi-thao.mp4`, trong video có cả tiếng Việt và tiếng Anh.

Nên nói rõ ngôn ngữ trong video và, nếu có, tên người, tên tổ chức xuất hiện trong đó. Hai thông tin này ảnh
hưởng nhiều nhất đến chất lượng.

Gọi đích danh skill: gõ `/video-transcript` trong Claude Code và Kiro, hoặc `$video-transcript` trong Codex.

## Tự chạy bằng tay, không cần agent

```bash
python scripts/setup_env.py
```

Lệnh in ra dòng `PYTHON=<đường dẫn>`. Dùng đúng trình Python đó cho các lệnh sau:

```bash
<python> scripts/transcribe.py "video.mp4" --lang vi,en --out "ket-qua"
<python> scripts/check_transcript.py "ket-qua" --lang vi,en
<python> scripts/fix_segments.py "ket-qua" --redo 00:23:58 00:24:37 vi --dry-run
<python> scripts/fix_segments.py "ket-qua" --rescue vi
```

Lệnh cuối dành cho bản ghi họp ồn, nhiều người nói chồng: nó cắt lại các đoạn còn bị chép thành câu quảng cáo
("Hãy subscribe cho kênh...") theo nhiều cách và giữ phần nghe ra được.

Mỗi script có `--help`. Cách chọn tùy chọn nằm trong `SKILL.md`; các lỗi hay gặp và cách sửa nằm trong
`references/quality-guide.md` và `references/troubleshooting.md`.

## Cấu trúc

```
video-transcript/
├── SKILL.md                         hướng dẫn cho agent (quy trình 8 bước)
├── README.md                        file này
├── scripts/
│   ├── setup_env.py                 tạo môi trường Python, in ra trình Python cần dùng
│   ├── transcribe.py                video/âm thanh → transcript
│   ├── check_transcript.py          báo cáo các chỗ cần xem lại
│   ├── fix_segments.py              nhận dạng lại, xóa hoặc cứu một khoảng thời gian
│   ├── selftest.py                  tự kiểm tra phần logic, không cần mô hình hay âm thanh
│   ├── _common.py                   phần dùng chung của các script
│   └── hallucination_patterns.txt   các câu Whisper hay bịa ra; thêm dòng mới khi gặp
└── references/
    ├── quality-guide.md             các kiểu lỗi, ví dụ thật và cách sửa
    └── troubleshooting.md           lỗi khi cài đặt và khi chạy
```
