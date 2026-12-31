# Công cụ và bản mod tiếng Việt cho bốn tập

Hana Awase New Moon (Nintendo Switch), bản v0:

| Tập | Title ID |
|---|---|
| Vol. 1 -Mizuchi Volume- | `0100378019CCC000` |
| Vol. 2 -Himeutsugi Volume- | `01008D8019CCE000` |
| Vol. 3 -Karakurenai Utsutsu Volume- | `0100380019CD0000` |
| Vol. 4 -Iroha Volume- | `010031A019CD2000` |

Bạn cần tự dump `romfs` và `exefs` từ bản game của mình. File của game và bản mod đã build không nằm trong repo; bản thử đóng gói sẵn ở trang [Releases](https://github.com/Foxiary/hana-awase-vi/releases).

## Bản mod làm gì

- Tiếng Việt nằm ở ô của tiếng Trung phồn thể, nút đổi tên thành "Tiếng Việt". Nhật, Anh và Trung giản thể giữ nguyên.
- Lần đầu mở game, con trỏ ở màn "Language Select" đứng sẵn ở "Tiếng Việt". Đã có file save thì vào CONFIG > TEXT > Language.
- Khi chọn Tiếng Việt, menu và tên mặc định của nhân vật chính hiển thị theo bản tiếng Anh.
- Khung tên người nói hiện tên tiếng Việt, lấy từ `hanaawase_speaker_vi.csv`. Các tên này là chữ trong file chạy, mỗi ngôn ngữ một bảng; `vi_exe.py` ghi bản tiếng Việt vào cuối `vn_font.ttf` và cho bảng tiếng Trung phồn thể trỏ vào đó.
- Chữ nghiêng: gõ `{,chữ}` trong cột `Tiếng Việt`, giống cột tiếng Anh.
- Bài thơ trong mục Poems là hình. `vi_buttons.py` vẽ lại từ cột `Tiếng Việt` của tab `Poems` (ô trống thì giữ tiếng Anh), đặt vào chỗ hình tiếng Trung phồn thể. Bốn tập dùng chung 64 bài.
- File chạy được vá để nạp thêm `vn_font.ttf` (font hệ thống của Switch thiếu chữ Việt), ngắt dòng theo từ và chừa mép phải.

Trạng thái: bản thử, chưa thử trên máy Switch thật. Khung tên và bài thơ tiếng Việt mới chạy trên mô phỏng, chưa xem trong game.

- Vol. 3: đã kiểm trên Ryujinx màn chọn ngôn ngữ; lời thoại và màn Config chưa được kiểm hết.
- Vol. 2: đã mở được trong game trên Astris (macOS); lời thoại chưa xem hết.
- Vol. 1, Vol. 4: chưa mở trong game; đoạn mã thêm vào mới chạy trên mô phỏng, kết quả giống Vol. 2.

## Build

Cần Python 3 và `pip install -r requirements.txt`. `vi_font.py` cần `Roboto-Regular.ttf` (Apache License 2.0); `vi_buttons.py` dùng font Times New Roman có sẵn trong Windows và macOS.

Các lệnh giống nhau cho cả bốn tập, công cụ tự nhận ra tập từ file game. Trong các lệnh dưới, `dump\` là bản game đã dump, `mod\` là thư mục kết quả. Chạy trong thư mục `tools`.

```powershell
mkdir mod\romfs, mod\exefs
python vi_font.py Roboto-Regular.ttf mod\romfs\vn_font.ttf
python vi_text.py dump\romfs\script_text.mrg sheet.xlsx mod\romfs\script_text.mrg
python vi_buttons.py dump\romfs mod\romfs sheet.xlsx preview
python vi_exe.py dump\exefs\main mod\exefs\main mod\romfs\vn_font.ttf
```

`sheet.xlsx` là cả bảng dịch tải về (trong Google Sheets: Tệp > Tải xuống > Microsoft Excel). Bảng chia tab theo route; script đọc mọi tab đang hiện có các cột `ID`, `English`, `Tiếng Việt`, bỏ qua tab ẩn, và ghép theo `ID` nên thứ tự tab không quan trọng. Mỗi dòng phải có đúng một lần; riêng tab `Bonus SS` chỉ giữ special story của tập đó (Vol. 3 giữ hai: Karakurenai và Utsutsu), dòng của các truyện còn lại hiện tiếng Anh. Hàng có `ID` không phải số bị `vi_text.py` bỏ qua: đó là tab `Poems` (chữ nằm trong ảnh), phần này do `vi_buttons.py` dùng. Cũng nhận một hoặc nhiều file CSV. Ô tiếng Việt để trống thì game hiện câu tiếng Anh.

Sheet Vol. 1 có thêm cột `Tiếng Việt (dịch lại)`. Thêm `--prefer` để lấy cột này ở dòng nào có chữ, các dòng còn lại vẫn lấy cột `Tiếng Việt`:

```powershell
python vi_text.py --prefer "Tiếng Việt (dịch lại)" dump\romfs\script_text.mrg sheet.xlsx mod\romfs\script_text.mrg
```

### Chữ nghiêng

Trong bảng dịch, bọc chữ cần nghiêng bằng `{,` và `}` như cột tiếng Anh: `Anh sẽ yêu em thật {,dịu dàng}.`, `{,Haizz}... Mệt quá.` Dấu cách quanh mã gõ sao cũng được, `vi_text.py` tự sắp lại lúc build.

- Cả câu nghiêng thì dài bao nhiêu cũng được. Phần nghiêng đứng sau chữ thường chỉ được tối đa 40 ký tự: dài hơn có thể làm game treo, nên `vi_text.py` để phần đó chữ thường và báo số dòng.
- Gõ sai mã (thiếu `}`, thiếu dấu phẩy, lồng nhau) thì build dừng và báo dòng sai.
- Cuối lượt, `vi_text.py` đếm các dòng bản tiếng Anh có chữ nghiêng mà bản tiếng Việt không có.

`vi_exe.py` chỉ nhận đúng file `main` của bản v0 của bốn tập trên (kiểm bằng build ID).

## Cài

| Máy | Chép `exefs` và `romfs` vào |
|---|---|
| Ryujinx | `%APPDATA%\Ryujinx\mods\contents\<title id>\Vietnamese\` |
| Astris (macOS) | `~/Documents/Ryujinx/mods/contents/<title id>/Vietnamese/` |
| Switch (Atmosphère) | `atmosphere\contents\<TITLE ID>\` |

Gỡ mod thì xoá thư mục vừa chép. Nếu save đang chọn Tiếng Việt, game gốc sẽ chạy bằng tiếng Anh.

## Tự thắng trận đánh bài, tối đa chỉ số

`battle_mod.py` tạo một bản mod riêng, cài chung được với bản tiếng Việt. `dump` cần có `exefs\main` và `romfs\allscr.mrg`.

```powershell
python battle_mod.py dump mod\SkipBattle --skip-battle
python battle_mod.py dump mod\MaxStats --max-stats
```

- `--skip-battle`: trận vẫn mở, nhưng dựng xong bàn bài là tính thắng luôn, không phải đánh lá nào. Sau đó là phần có sẵn của game: màn thắng, điểm thưởng, thứ hạng, phần mở khoá sau trận, màn chia điểm vào chỉ số. Áp dụng cho cả trận trong cốt truyện lẫn phòng xếp hạng (Hana Utsushi Ranking). Kết quả là file `exefs\<build ID>.ips`.
- Bật/tắt ngay trong game (cả bốn tập): **Config → OPTION → Auto-win Battles**, dòng nằm dưới bảng phím. Mặc định là ON; đổi xong có tác dụng từ trận kế tiếp. Lựa chọn lưu cùng phần cài đặt của game, ở một ô game không dùng; nút "Return to Default Settings" đưa về ON. Tên dòng được ghép từ chữ trong các hình có sẵn của game nên cùng kiểu với các dòng khác; khi game để tiếng Nhật hoặc tiếng Trung, các hình đó không được nạp nên tên dòng vẽ bằng font thường. Bản game chưa có địa chỉ trong `SWITCHES` thì luôn tự thắng, không có công tắc.
- `--max-stats`: vẫn đánh bài, nhưng sáu chỉ số lên mức tối đa ngay trước mỗi trận trong cốt truyện. Kết quả là file `romfs\allscr.mrg`. Chỉ số được lưu vào save, gỡ mod không trả lại như cũ.
- Dùng cả hai cờ cùng lúc được.
- Ở route Mizuchi (Vol. 2) có trận số 33 mà thắng hay thua đều ra bad end, mỗi bên một kết cục. Muốn xem kết cục khi thua thì chuyển Auto-win Battles sang OFF trước trận đó.

Cài như bản tiếng Việt, mỗi mod một thư mục, ví dụ `...\<title id>\SkipBattle\`. Trên Switch thật, file `.ips` để ở `atmosphere\exefs_patches\SkipBattle\`.

Trạng thái: bản cho Vol. 2 (Himeutsugi) đã tự thắng được trong game trên Astris, cài cùng bản tiếng Việt. Vol. 1, 3, 4 mới chạy trên mô phỏng (trận bài và công tắc trong Config cho kết quả giống Vol. 2), chưa thử trong game. `--max-stats` chưa thử trong game.

## Các file

| File | Việc |
|---|---|
| `hanaawase_text.py` | Xuất chữ trong game ra `.xlsx` (Nhật, Trung, Anh, người nói). `python hanaawase_text.py dump\romfs out` |
| `hanaawase_speakers.py` | Tìm người nói của từng dòng từ kịch bản; bảng tên nằm trong file |
| `hanaawase_speaker_map.csv` | Mã khung tên → nhân vật, kèm căn cứ |
| `vi_text.py`, `vi_buttons.py`, `vi_exe.py`, `vi_font.py` | Bốn bước build ở trên |
| `vi_poems.py` | Vẽ hình bài thơ tiếng Việt cho `vi_buttons.py` |
| `hanaawase_speaker_vi.csv` | Tên người nói tiếng Anh → tiếng Việt, cho khung tên |
| `vi_italic.py` | Sắp lại mã chữ nghiêng cho game hiển thị đúng, `vi_text.py` gọi khi build |
| `battle_mod.py` | Tự thắng trận đánh bài hoặc tối đa chỉ số (mục trên) |
| `a64.py` | Trình hợp dịch AArch64 nhỏ cho `vi_exe.py` và `battle_mod.py` |
| `mrg.py`, `mzx0.py`, `scripttext.py`, `allscr.py`, `picture.py` | Phần chung của engine HuneX |

Năm file cuối cũng nằm ở [Otome Translator](https://github.com/Foxiary/Otome-Translator), thư mục `engines/hunex`. Sửa ở một nơi thì chép sang nơi kia.
