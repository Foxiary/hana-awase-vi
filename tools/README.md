# Công cụ và bản mod tiếng Việt cho Vol. 2 và Vol. 3

Hana Awase New Moon (Nintendo Switch), bản v0:

| Tập | Title ID |
|---|---|
| Vol. 2 -Himeutsugi Volume- | `01008D8019CCE000` |
| Vol. 3 -Karakurenai Utsutsu Volume- | `0100380019CD0000` |

Bạn cần tự dump `romfs` và `exefs` từ bản game của mình. File của game và bản mod đã build không nằm trong repo; bản thử đóng gói sẵn ở trang [Releases](https://github.com/Foxiary/hana-awase-vi/releases).

## Bản mod làm gì

- Tiếng Việt nằm ở ô của tiếng Trung phồn thể, nút đổi tên thành "Tiếng Việt". Nhật, Anh và Trung giản thể giữ nguyên.
- Lần đầu mở game, con trỏ ở màn "Language Select" đứng sẵn ở "Tiếng Việt". Đã có file save thì vào CONFIG > TEXT > Language.
- Khi chọn Tiếng Việt, menu và tên nhân vật mặc định hiển thị theo bản tiếng Anh.
- File chạy được vá để nạp thêm `vn_font.ttf` (font hệ thống của Switch thiếu chữ Việt), ngắt dòng theo từ và chừa mép phải.

Trạng thái: bản thử, chưa thử trên máy Switch thật.

- Vol. 3: đã kiểm trên Ryujinx màn chọn ngôn ngữ; lời thoại và màn Config chưa được kiểm hết.
- Vol. 2: đã build và chạy giả lập từng đoạn mã được vá, chưa chạy trong game.

## Build

Cần Python 3 và `pip install -r requirements.txt`. `vi_font.py` cần `Roboto-Regular.ttf` (Apache License 2.0); `vi_buttons.py` dùng font Times New Roman có sẵn trong Windows và macOS.

Các lệnh giống nhau cho cả hai tập, công cụ tự nhận ra tập từ file game. Trong các lệnh dưới, `dump\` là bản game đã dump, `mod\` là thư mục kết quả. Chạy trong thư mục `tools`.

```powershell
mkdir mod\romfs, mod\exefs
python vi_font.py Roboto-Regular.ttf mod\romfs\vn_font.ttf
python vi_text.py dump\romfs\script_text.mrg sheet.xlsx mod\romfs\script_text.mrg
python vi_buttons.py dump\romfs mod\romfs preview
python vi_exe.py dump\exefs\main mod\exefs\main mod\romfs\vn_font.ttf
```

`sheet.xlsx` là cả bảng dịch tải về (trong Google Sheets: Tệp > Tải xuống > Microsoft Excel). Bảng chia tab theo route; script đọc mọi tab đang hiện có các cột `ID`, `English`, `Tiếng Việt`, bỏ qua tab ẩn, và ghép theo `ID` nên thứ tự tab không quan trọng. Mỗi dòng phải có đúng một lần. Hàng có `ID` không phải số (tab `Poems`, chữ lấy từ ảnh) được bỏ qua. Cũng nhận một hoặc nhiều file CSV. Ô tiếng Việt để trống thì game hiện câu tiếng Anh.

`vi_exe.py` chỉ nhận đúng file `main` của bản v0 của hai tập trên (kiểm bằng build ID).

## Cài

| Máy | Chép `exefs` và `romfs` vào |
|---|---|
| Ryujinx | `%APPDATA%\Ryujinx\mods\contents\<title id>\Vietnamese\` |
| Astris (macOS) | `~/Documents/Ryujinx/mods/contents/<title id>/Vietnamese/` |
| Switch (Atmosphère) | `atmosphere\contents\<TITLE ID>\` |

Gỡ mod thì xoá thư mục vừa chép. Nếu save đang chọn Tiếng Việt, game gốc sẽ chạy bằng tiếng Anh.

## Bỏ qua trận đánh bài, tối đa chỉ số

`battle_mod.py` vá `romfs\allscr.mrg`. Đây là bản mod riêng, không đụng file nào của bản tiếng Việt nên cài chung được.

```powershell
python battle_mod.py dump\romfs\allscr.mrg mod\romfs\allscr.mrg --skip-battle
python battle_mod.py dump\romfs\allscr.mrg mod\romfs\allscr.mrg --max-stats
```

- `--skip-battle`: trận trong cốt truyện tự tính là thắng. Trận mà thua cũng ra một kết cục riêng thì vẫn phải đánh; thêm `--skip-all` để bỏ luôn trận đó (luôn thắng). Phòng xếp hạng (Hana Utsushi Ranking) cũng bị bỏ qua: chọn vào là truyện đi tiếp, nên không xem được các cảnh phụ với đối thủ trong phòng này. Muốn giữ phòng thì thêm `--keep-ranking`.
- `--max-stats`: vẫn đánh bài, nhưng sáu chỉ số lên mức tối đa ngay trước mỗi trận. Chỉ số được lưu vào save, gỡ mod không trả lại như cũ.
- Dùng cả hai cờ cùng lúc được. Kèm `--keep-ranking` thì ngoài trận kể trên chỉ còn đánh ở phòng xếp hạng, với chỉ số tối đa.

Trạng thái: bản cho Vol. 2 (Himeutsugi, title ID `01008D8019CCE000`) đã qua được hai trận đầu trong game (giả lập Astris); phần bỏ phòng xếp hạng và `--max-stats` mới đối chiếu file, chưa thử trong game. Vol. 3 chưa thử; nếu kịch bản khác dạng, công cụ báo lỗi và không ghi file.

## Các file

| File | Việc |
|---|---|
| `hanaawase_text.py` | Xuất chữ trong game ra `.xlsx` (Nhật, Trung, Anh, người nói). `python hanaawase_text.py dump\romfs out` |
| `hanaawase_speakers.py` | Tìm người nói của từng dòng từ kịch bản; bảng tên nằm trong file |
| `hanaawase_speaker_map.csv` | Mã khung tên → nhân vật, kèm căn cứ |
| `vi_text.py`, `vi_buttons.py`, `vi_exe.py`, `vi_font.py` | Bốn bước build ở trên |
| `battle_mod.py` | Bỏ qua trận đánh bài hoặc tối đa chỉ số (mục trên) |
| `a64.py` | Trình hợp dịch AArch64 nhỏ cho `vi_exe.py` |
| `mrg.py`, `mzx0.py`, `scripttext.py`, `allscr.py`, `picture.py` | Phần chung của engine HuneX |

Năm file cuối cũng nằm ở [Otome Translator](https://github.com/Foxiary/Otome-Translator), thư mục `engines/hunex`. Sửa ở một nơi thì chép sang nơi kia.
