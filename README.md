# Ink Mountain Studio 墨

Xưởng sản xuất video truyện tu tiên / manhwa (ảnh AI + chuyển động camera + giọng đọc nữ) cho 2 kênh YouTube:
**Mặc Sơn Kể Truyện** (VN) và **Ink Mountain Tales** (quốc tế). Đổi tên kênh ở tab *Kênh & Giọng đọc*.

## Chạy
```bash
./run.sh            # mở http://localhost:8765
```
Lần đầu: điền key vào `.env` (đã tạo sẵn từ `.env.example`), rồi chạy lại `./run.sh`.

| Key | Dùng cho | Bắt buộc? |
|---|---|---|
| `ANTHROPIC_API_KEY` | Tạo series, viết kịch bản, SEO, ý tưởng trong dashboard | Không bắt buộc nếu bạn nhờ Claude Code viết |
| `IMAGE_PROVIDER=gemini` + `GEMINI_API_KEY` | Ảnh phân cảnh; gửi kèm ảnh tham chiếu nhân vật → giữ mặt nhân vật ổn định | Có (để có ảnh thật) |
| hoặc `IMAGE_PROVIDER=openai` + `OPENAI_API_KEY` | Phương án thay thế | |
| `ELEVENLABS_API_KEY` | Giọng đọc cao cấp (mặc định dùng edge-tts miễn phí) | Không |
| `YOUTUBE_API_KEY` | Thống kê kênh, theo dõi đối thủ, tìm video outlier | Không |

## Quy trình 1 tập
1. **Series & Tập** → tạo series (chọn trope) → *Viết kịch bản* (hoặc trong Claude Code: “viết tập 2 cho mac-than-ky”).
2. **Phòng dựng** → Tạo ảnh → duyệt, tạo lại cảnh lỗi → Giọng đọc → Dựng video (mỗi kênh).
3. SEO pack → Thumbnail → copy tiêu đề / mô tả (đã có timestamp chương) / tags → đăng → *Đánh dấu đã đăng*.
4. Dựng 3 Shorts để kéo khán giả về tập dài.

Hoặc trọn gói bằng dòng lệnh: `.venv/bin/python -m studio.cli produce <slug> <tập> --minutes 15`

## Nhạc nền & thương hiệu
- Bỏ file `.mp3` không bản quyền (YouTube Audio Library) vào `assets/music/` hoặc `assets/music/<mood>/`
  (mood: epic, tense, sad, mysterious, calm…). Nhạc tự giảm âm lượng khi có giọng đọc.
- Logo watermark: `assets/logo_vn.png`, `assets/logo_en.png` (PNG nền trong suốt).
- Font thumbnail: bỏ `.ttf` hỗ trợ tiếng Việt (VD: *Be Vietnam Pro Black*, *Montserrat ExtraBold*) vào `assets/fonts/`.

## Cấu trúc
```
studio/      lõi: story (Claude) · images · tts · render (ffmpeg) · thumbnail · publish · youtube
dashboard/   FastAPI + giao diện web
channels/    cấu hình 2 kênh (giọng, giờ đăng, RPM, đối thủ)
projects/    dữ liệu series/tập/ảnh/âm thanh/video
.claude/     agent cho Claude Code: ink-writer, ink-reviewer, ink-strategist
```
# ink-mountain-studio
