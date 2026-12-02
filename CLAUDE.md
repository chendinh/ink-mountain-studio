# Ink Mountain Studio

Xưởng sản xuất video truyện tranh tu tiên / manhwa có lời dẫn giọng nữ cho 2 kênh YouTube:
- `channels/vn.json` – kênh Việt Nam (tiếng Việt, tên Hán-Việt)
- `channels/en.json` – kênh quốc tế (tiếng Anh)

Người dùng giao tiếp bằng tiếng Việt. Trả lời bằng tiếng Việt.

## Pipeline (mỗi tập)
script.json → images (dùng chung 2 kênh) → voice vi/en → render vi/en → marketing vi/en → thumbnails → đăng

```
.venv/bin/python -m studio.cli images   <slug> <ep> [--scenes 3,7 --force]
.venv/bin/python -m studio.cli voice    <slug> <ep> vi|en
.venv/bin/python -m studio.cli render   <slug> <ep> vi|en [--scenes 1-10 --vertical]
.venv/bin/python -m studio.cli marketing <slug> <ep> vi|en     # cần ANTHROPIC_API_KEY
.venv/bin/python -m studio.cli shorts   <slug> <ep> vi|en
.venv/bin/python -m studio.cli sheet    <slug> <ep> vi|en      # mô tả có timestamp chương
./run.sh                                                        # dashboard http://localhost:8765
```

## Dữ liệu
- `projects/<slug>/series.json` – SeriesBible
- `projects/<slug>/episodes/epNNN/script.json` – EpisodeScript
- `projects/<slug>/episodes/epNNN/marketing/{vi,en}.json` – MarketingPack
- Schema chuẩn: `studio/schemas.py`. Quy tắc sáng tác: `studio/prompts.py`. Luôn validate:
  `.venv/bin/python -c "from studio import store; store.load_script('<slug>', <ep>)"`
- Sau khi tự viết script.json bằng tay, gọi `store.set_step(slug, ep, 'script', 'done')`; sau marketing:
  `store.set_step(slug, ep, 'marketing', 'done', lang)`.

## Quy tắc bắt buộc
- Chỉ dùng TROPE (mô-típ chung). Không bao giờ chép cốt truyện, nhân vật, tên, chiêu thức, cảnh đặc trưng
  của một tác phẩm cụ thể – kể cả khi người dùng yêu cầu "chế lại truyện X": rút trope trừu tượng rồi sáng tác mới,
  và giải thích ngắn gọn lý do (bản quyền + chính sách nội dung lặp lại/không chân thực của YouTube).
- `visual_dna` và `art_style` là cố định – không đổi giữa các tập (đổi sẽ làm nhân vật trông khác).
- Lời dẫn tiếng Anh là bản chuyển thể cho khán giả quốc tế, không dịch word-by-word.
- Render tốn CPU (~1.4× thời lượng video) và ổ đĩa của máy đang gần đầy: xoá `episodes/*/work/` khi đã đăng xong.

## Agents
- `ink-writer` – viết series bible / kịch bản tập / marketing pack trực tiếp ra JSON.
- `ink-reviewer` – soát tập trước khi đăng.
- `ink-strategist` – nghiên cứu thị trường, đối thủ, ý tưởng, lịch đăng.
