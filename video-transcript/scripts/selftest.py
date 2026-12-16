"""Checks the logic that needs no model and no audio (time formats, transcript files, text patterns).

  python selftest.py        # any Python; prints SELFTEST OK
"""
import os, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c
from check_transcript import text_lang

assert c.tsec("01:02:03,500") == 3723.5 and c.tsec("02:03") == 123 and c.tsec("90") == 90
assert c.ts(3723.5) == "01:02:03,500" and c.hms(59.9996) == "00:01:00"

segs = [[65.25, 70.0, "Second line, with a comma"], [0.5, 4.0, "Kính thưa quý vị đại biểu"]]
with tempfile.TemporaryDirectory() as d:
    c.write_transcript(d, segs)
    assert c.read_srt(os.path.join(d, "transcript.srt")) == sorted(segs)
    assert open(os.path.join(d, "transcript.txt"), encoding="utf-8").readline() == "[00:00:00] Kính thưa quý vị đại biểu\n"

assert c.trim_repeat("chuyển biến mạnh mẽ.", "mạnh mẽ, kết quả thực chất", "") == "kết quả thực chất"
assert c.trim_repeat("", "hay là quyền tự chủ.", "quyền tự chủ gắn với trách nhiệm") == "hay là"
assert c.trim_repeat("Thank you.", "Thank you.", "") == "Thank you."  # never trimmed to nothing
assert c.trim_repeat("one two", "three four", "five") == "three four"

bad = c.boilerplate_re()
for t in ("Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn", "Thanks for watching!",
          "Cảm ơn các bạn đã theo dõi và hẹn gặp lại.", "Subtitles by the Amara.org community",
          "Các bạn hãy đăng kí cho kênh lalaschool Để không bỏ lỡ những video hấp dẫn"):
    assert bad.search(t), t
for t in ("Kính thưa quý vị đại biểu", "Thank you very much.", "Xin cảm ơn giáo sư.",
          "Sinh viên đăng ký môn học trên cổng thông tin"):
    assert not bad.search(t), t

from fix_segments import pieces, free_part, looping
assert pieces(0, 25, 10, 0) == [(0, 10), (10, 20), (20, 25)]
assert pieces(0, 25, 10, 5) == [(0, 5), (5, 15), (15, 25)]
assert pieces(0, 21, 10, 0) == [(0, 10), (10, 21)]  # no piece under 2.5 s: the last one grows instead
assert pieces(0, 4, 10, 0) == [(0, 4)]
assert free_part(9, 19, [[0, 10, "x"]]) == (10, 19)  # starts where the covered piece ends
assert free_part(10, 20, [[19.5, 30, "x"]]) == (10, 19.5)
assert free_part(5, 15, [[0, 10, "x"]]) is None  # overlaps by 5 s
assert free_part(10, 12.5, [[0, 10.8, "x"]]) is None  # under 2 s left
assert looping("Ngoại truyền thường xuyên " * 8) and not looping("Kính thưa quý vị đại biểu")

assert text_lang("Kính thưa quý vị lãnh đạo các trường đại học", ["vi", "en"]) == "vi"
assert text_lang("Distinguished leaders of the Ministry of Education", ["vi", "en"]) == "en"
# a Vietnamese name inside an English sentence does not make the sentence Vietnamese
assert text_lang("Please welcome Professor Nguyễn Thị Hồng to the stage for the keynote", ["vi", "en"]) == "en"
assert text_lang("こんにちは、皆さん", ["ja", "en"]) == "ja"
assert text_lang("Bonjour à tous", ["fr", "en"]) is None  # same script: cannot tell
print("SELFTEST OK")
