# transcript

Kho này chứa skill **video-transcript** cho các AI agent (Claude Code, Codex, Antigravity, Kiro…). Skill tạo
transcript có mốc thời gian từ file video hoặc ghi âm trên máy, chạy hoàn toàn trên máy bằng faster-whisper
(mô hình Whisper large-v3), xử lý được bản ghi dài nhiều giờ và bản ghi xen kẽ hai ngôn ngữ như Việt – Anh.

- Cài đặt và cách dùng: [video-transcript/README.md](video-transcript/README.md)
- Hướng dẫn dành cho agent: [video-transcript/SKILL.md](video-transcript/SKILL.md)

## Cài nhanh

```bash
git clone https://github.com/pino2704/transcript
```

Sau đó chép thư mục `transcript/video-transcript` vào thư mục skill của nền tảng bạn dùng, giữ nguyên tên thư
mục `video-transcript`. Ví dụ với Claude Code:

```bash
cp -r transcript/video-transcript ~/.claude/skills/video-transcript
```

Đường dẫn cho Codex, Antigravity và Kiro nằm trong README của skill.
