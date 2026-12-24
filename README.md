# Hana Awase — Dự án Việt hóa (*華アワセ / New Moon*)

Kho lưu trữ quy chuẩn dịch thuật, skill dự án và tiến độ Việt hóa series otome ***Hana Awase*** (*華アワセ / Hana Awase New Moon*).

## Cấu trúc thư mục

* `.agents/skills/hana-awase-vi-translate/SKILL.md` — Skill dự án quy định bảng thuật ngữ chốt cứng, giọng văn theo từng loại cảnh, voice guide từng nhân vật, bảng xưng hô không dùng "hoặc" và quy tắc dấu câu (bao gồm xử lý dấu `——` theo bản tiếng Anh và giữ nhịp thơ cho các câu đề từ/waka). Khi mở repo này làm thư mục làm việc trong Velox, skill sẽ tự động nạp và có thể chỉnh sửa trực tiếp ngay trong repo.
* `tools/` — Công cụ tách chữ, ghi bản dịch vào game và build bản mod tiếng Việt cho Vol. 2 và Vol. 3. Xem [tools/README.md](tools/README.md).
* `docs/hana-awase-translation-note.md` — Tài liệu ghi chú tổng hợp về thế giới quan 4 phần (*Mizuchi-hen*, *Himeutsugi-hen*, *Karakurenai/Utsutsu-hen*, *Iroha-hen*), bảng thuật ngữ và quy chuẩn xưng hô.
* `scripts/Hana Awase Vol 1 - Mizuchi (JP_EN).xlsx` — Bảng kịch bản Vol. 1 (*Mizuchi-hen*), **17.518 dòng**, 16.117 dòng đã có tiếng Việt. 1.394 dòng thuộc các cảnh nhạy cảm còn để trống.
* `scripts/Hana Awase Vol 2 - Himeutsugi (JP_EN).xlsx` — Bảng kịch bản Vol. 2 (*Himeutsugi-hen*), **19.851 dòng**. 771 dòng đã dịch xong nhưng chưa có trong file này.
* `scripts/Hana Awase Vol 3 - Karakurenai Utsutsu (JP_EN).xlsx` — Bảng kịch bản Vol. 3 (*Karakurenai/Utsutsu-hen*), **24.278 dòng** (nguồn dịch chính: tiếng Nhật, đối chiếu Trung/Anh).
* `scripts/Hana Awase Vol 4 - Iroha (JP_EN).xlsx` — Bảng kịch bản Vol. 4 (*Iroha-hen*), **16.079 dòng**, 15.706 dòng đã có tiếng Việt. 373 dòng còn để trống, phần lớn thuộc các cảnh nhạy cảm.

## Tải bản mod (Vol. 2 và Vol. 3)

Bản thử đóng gói sẵn nằm ở trang [Releases](https://github.com/Foxiary/hana-awase-vi/releases), mỗi tập một file zip. Cách cài ghi trong `README_CAI_DAT.txt` bên trong file zip.

Ở Vol. 2, 771 dòng đã dịch xong nhưng chưa có trong bản mod, game hiện câu tiếng Anh ở các chỗ đó.

## Tiến độ hiện tại (Vol. 3)

| Phạm vi | Nội dung | Trạng thái |
|---|---|---|
| ID `0` – `26` | Menu tuyến truyện, câu đề từ Vọng Nguyệt & dòng hệ thống | Hoàn thành (27/27 dòng) |
| ID `27` – `188` | Truyện ngắn Himeutsugi — *“Vượt đại dương, đôi ta nối nhịp sao hè”* | Hoàn thành (162/162 dòng) |
| ID `189` – `332` | Truyện ngắn Iroha — *“Đôi ta cùng khoác sắc hoa không hương”* | Hoàn thành (144/144 dòng) |
| ID `333` – `491` | Truyện ngắn Karakurenai — *“Vút bay giữa sắc lá thu nhuộm tình vĩnh cửu”* | Hoàn thành (159/159 dòng) |
| ID `492` – `663` | Truyện ngắn Mizuchi — *“Làn gió hoa nghỉ chân, cơn gió tình ôm lấy nhau”* | Hoàn thành (172/172 dòng) |
| ID `664` – `821` | Truyện ngắn Utsutsu — *“Đầu con đường mộng, hơi thở giữa đêm không trăng”* | Hoàn thành (158/158 dòng) |
| ID `822` – `24277` | Toàn bộ kịch bản chính, tuyến nhân vật & UI cuối | Hoàn thành (23.456/23.456 dòng) |

**Tổng tiến độ Vol. 3:** `24.278 / 24.278` dòng (**100%** — đã kiểm tra tự động: 0 dòng trống, 0 lỗi dấu `——`, 0 ký tự Nhật/Trung sót, 0 lỗi mã markup).
