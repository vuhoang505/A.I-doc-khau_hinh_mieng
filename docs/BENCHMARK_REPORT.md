# Kết quả đo trên máy thử

Ngày 19/12/2026. Windows x64, Ryzen 5 7535HS, 6 nhân và 12 luồng, RAM khả dụng cho Windows 7,19 GiB, GPU Radeon và RTX 4050 Laptop. Các phép đo chạy cục bộ trong môi trường phát triển với mức **Cân bằng**. Xem [cấu hình](ENVIRONMENT_REPORT.md), [dữ liệu từng lượt](../benchmarks/results.json), [nguồn và điều kiện sử dụng mẫu](../THIRD_PARTY_NOTICES.md).

Các con số mô tả từng lượt đo, chịu ảnh hưởng bộ nhớ đệm, tải nền và quản lý năng lượng. Không có phiên camera vật lý hay cửa sổ ứng dụng đang chạy. Không dùng âm thanh, tham chiếu hoặc tên video làm dữ liệu cho mô hình.

## Lượt đối chiếu sau nâng cấp câu ngắn

[Kết quả trên 126 mẫu ngắn](SHORT_PHRASES.md) tách các lần hiện sai chữ và các lần bị trống. Khi tắt rồi bật **Câu ngắn** trên cùng hình, số lần khớp toàn bộ tăng từ 5 lên 8 trên 21 lượt “xin chào” và từ 8 lên 14 trên 30 lượt “hello”. Mốc thời gian ảnh tiếng Anh ở lượt này giả định 15 FPS. Hai nhóm câu khác không tăng số lần khớp ở lượt chính.

[Đo lại tám lượt](../benchmarks/short_regression.json) gồm hai cách giải mã tiếng Việt, hai video tiếng Anh có bản lời, hai lượt phát vào nhánh trực tiếp và hai lượt giao diện ẩn. Cùng máy và mô hình với đợt đầu. Một số phép đo trùng thời gian với kiểm thử khác. Không dùng chênh lệch thời gian giữa hai đợt để kết luận tốc độ.

| Tệp và bộ giải mã | Lỗi từ / tổng từ | WER | Lỗi ký tự / tổng ký tự | CER |
|---|---:|---:|---:|---:|
| VLR 1–6 · CTC | 42 / 120 | 35,00% | 120 / 401 | 29,93% |
| VLR 1–6 · kết hợp | 41 / 120 | 34,17% | 114 / 401 | 28,43% |
| CDC Antivirals · CPU | 140 / 156 | 89,74% | 572 / 733 | 78,04% |
| Weekly Address · CPU | 141 / 669 | 21,08% | 424 / 3.146 | 13,48% |

Phát tệp theo thời gian thực vào nhánh camera cho 208/209 khung tiếng Việt với ba dòng và 1.794/1.794 khung tiếng Anh với 12 dòng. Nhánh tiếng Việt mất một khung khi hàng đợi đầy. Không bỏ đoạn nào do quá tải suy luận. Hai lượt Qt ngoài màn hình lần lượt dựng lại 112 và 875 lần, không ghi nhận khoảng cách giữa các sự kiện đo vượt 100 ms. Chưa xác minh với trình điều khiển webcam.

Các bảng phía dưới lưu số liệu gốc của phiên bản đầu để đối chiếu, bao gồm các lượt DirectML chưa được đo lại riêng với tính năng câu ngắn.

## Tiếng Việt ở lần đo đầu

[Sáu đoạn VLR](https://zenodo.org/records/19709456) gồm tệp đầu tiên ở mỗi phần 1–6. Tổng 39,768 giây, MP4 320×320, 23–60 FPS, PyAV xác nhận không có luồng audio. Nhãn đã được tác giả tạo tự động bằng ASR. Đây là phép đối chiếu kỹ thuật với nhãn đó. Chưa có tập đánh giá do con người xác nhận và chưa xác định trùng lặp với dữ liệu đã huấn luyện của VietLip.

| Phần | Hình đủ điều kiện / đã xử lý | Lỗi từ CTC / 20 | Lỗi từ kết hợp / 20 | Lỗi ký tự CTC / tổng | Lỗi ký tự kết hợp / tổng |
|---|---:|---:|---:|---:|---:|
| 1 | 129 / 129 | 5 | 6 | 11 / 69 | 13 / 69 |
| 2 | 97 / 116 | 6 | 6 | 20 / 69 | 20 / 69 |
| 3 | 0 / 183 | 20 | 20 | 60 / 60 | 60 / 60 |
| 4 | 115 / 115 | 2 | 1 | 5 / 69 | 2 / 69 |
| 5 | 209 / 209 | 6 | 4 | 15 / 68 | 10 / 68 |
| 6 | 232 / 232 | 3 | 4 | 9 / 66 | 9 / 66 |
| Tổng | 782 / 984 | 42 / 120 | 41 / 120 | 120 / 401 | 114 / 401 |

| Chỉ số | CTC mặc định | CTC + decoder 3 nhánh |
|---|---:|---:|
| WER | 35,00% | 34,17% |
| CER | 29,93% | 28,43% |
| Số đoạn có lời | 9 | 9 |
| Số clip có lời | 5 / 6 | 5 / 6 |
| Nạp mô hình một lần | 5,184 s | 4,002 s |
| Tổng xử lý 6 clip sau khi nạp | 27,138 s | 31,584 s |
| Đỉnh bộ nhớ tiến trình đo | 1.061,2 MiB | 1.197,8 MiB |

Phần 3 không phát hiện mặt, nên đầu ra trống và tất cả từ của nhãn được tính là xóa. Trong khảo sát ban đầu còn có một mẫu phần 7 với nhãn lặp bất thường. Mẫu đó nằm ngoài phép đo cố định 1–6 và không tham gia tổng. Không điều chỉnh mô hình theo bộ thử. Chênh lệch một lần sửa từ giữa hai decoder không đủ để khẳng định cải thiện chung.

[scripts/evaluate_vlr.py](../scripts/evaluate_vlr.py) chạy tuần tự trong một tiến trình, tạo bộ theo dõi mới cho mỗi tệp, dùng cùng bộ chia đoạn và adapter với ứng dụng. Đọc nhãn của từng clip sau khi đã chốt kết quả. Thời gian trên không gồm khởi động Python, chuẩn bị thư viện hoặc ghi báo cáo.

## Tiếng Anh có bản lời

Chạy toàn bộ tệp với Auto-AVSR CTC trên CPU. Tính cả lời khi khuôn mặt không hiện rõ. Giữ nguyên các lỗi do bỏ qua hình, ngắt câu, cảnh khác người nói và khác biệt giữa phụ đề với lời thực tế.

| Nguồn | Độ dài | Hình đủ / xử lý | Câu có chữ / đoạn suy luận | Thời gian toàn tác vụ | WER | CER |
|---|---:|---:|---:|---:|---:|---:|
| [CDC, Antivirals](https://commons.wikimedia.org/wiki/File:Wes_Studi-_Antivirals.webm) · [bản lời](https://archive.cdc.gov/www_cdc_gov/digital-social-media-tools/cdctv/anti-virals-60/antivirals-60-sec-transcript.html) | 59,957 s | 695 / 1.498 | 8 / 13 | 29,469 s | 141 / 156 = 90,38% | 576 / 733 = 78,58% |
| [Weekly Address, 25/07/2015](https://commons.wikimedia.org/wiki/File:2015-07-25_President_Obama%27s_Weekly_Address.webm) · [phụ đề Anh](https://commons.wikimedia.org/wiki/TimedText:2015-07-25_President_Obama%27s_Weekly_Address.webm.en.srt) | 249,268 s | 5.766 / 6.230 | 41 / 43 | 143,454 s | 145 / 669 = 21,67% | 427 / 3.146 = 13,57% |

Tệp CDC có nhiều cảnh và nhiều người nói, một chú thích lời chào bằng tiếng Cherokee. Loại nhãn vai trong ngoặc vuông, giữ phần lời. Tệp thứ hai chủ yếu nói trực diện, bản 480p. Bỏ định dạng SRT, số dòng, timestamp và nhãn người nói đầu tiên. Khoảng chênh lớn cho thấy cần kiểm tra trên chính điều kiện quay dự định sử dụng. Không tính trung bình hai video thành độ chính xác tiếng Anh.

WER và CER là khoảng cách Levenshtein chia cho số đơn vị tham chiếu. Chuẩn hóa NFC, không phân biệt hoa thường, giữ dấu tiếng Việt, chuẩn hóa nháy đơn cong, bỏ dấu câu ngoài từ. Đơn vị từ Việt tách theo khoảng trắng và biên dấu câu, gần với âm tiết. CER dùng ký tự Unicode sau khi ghép các đơn vị không kèm khoảng trắng. Hai chỉ số càng thấp càng tốt và có thể lớn hơn 100% khi chèn nhiều. Chúng không phải xác suất mô hình đọc đúng.

## CPU và DirectML

Nguồn chung là [PSA của CDC](https://commons.wikimedia.org/wiki/File:60sec_PSA_by_Wes_Studi.webm), 59,915 giây, VP9, 1280×720, 29,97 FPS. Mỗi lượt [đo phân tích tệp](../scripts/benchmark.py) khởi tạo tiến trình mới với Auto-AVSR INT8. Cả ba lượt giải mã 1.794 hình, chọn 1.497 theo nhịp 25 Hz, có 1.491 hình đủ điều kiện và 10/10 đoạn tạo lời. 297 hình ngoài nhịp là chủ đích lấy mẫu. Không mất hình hay đoạn do hàng đợi đầy. Hàng đợi quan sát được tối đa ba hình.

| Chỉ số | CPU | DirectML 0 + CPU | DirectML 1 + CPU |
|---|---:|---:|---:|
| Toàn tác vụ, giây | 39,235 | 40,969 | 39,328 |
| Thời gian chạy / thời lượng video | 0,655 | 0,684 | 0,656 |
| Nạp bộ nhận diện, ms | 2.513 | 3.900 | 4.868 |
| Theo dõi, p50 / p95, ms | 20,75 / 33,61 | 21,35 / 31,54 | 20,38 / 25,48 |
| Suy luận, p50 / p95, ms | 1.312 / 1.621 | 987 / 2.947 | 596 / 2.498 |
| Từ hình cuối tới kết quả, p50 / p95, ms | 1.418 / 1.744 | 1.174 / 3.339 | 714 / 2.726 |
| Đỉnh RAM tiến trình con, MiB | 616,3 | 982,2 | 479,8 |

Thời gian toàn tác vụ tính cả tạo và đóng tiến trình. Suy luận được đo sau bước nạp. Độ trễ tính từ lúc thu **hình cuối của đoạn** đến lúc giải mã xong, gồm thời gian chờ xử lý. Người dùng còn phải chờ tích lũy hình để hình thành đoạn và chờ vẽ phụ đề. Thời gian theo dõi lấy từ các mẫu xem trước quan sát được. p50 là trung vị, p95 là phân vị 95. Ít đoạn khiến p95 nhạy với vài lần chạy chậm.

Chỉ số thiết bị DirectML theo thứ tự của runtime. Việc khởi tạo được provider không cho biết bao nhiêu toán tử đã chạy trên từng GPU. CPU có thời gian toàn tác vụ thấp nhất trong ba lượt và ít chênh lệch giữa trung vị với p95. Vì vậy chọn CPU cho cấu hình tự động trên máy thử. VietLip dùng PyTorch CPU. Chưa đo bản GPU của mô hình này.

## Đường xử lý trực tiếp

[scripts/stream_probe.py](../scripts/stream_probe.py) phát hình thật theo timestamp vào nhánh trực tiếp, chặn việc gọi thiết bị vật lý, đọc vùng nhớ xem trước mỗi khoảng 16 ms. Đo trong một tiến trình thử, **không có webcam, cửa sổ hoặc phép đo tốc độ vẽ Qt**. Mỗi ngôn ngữ chạy CTC trên CPU.

| Chỉ số | VLR phần 5 · tiếng Việt | CDC PSA · tiếng Anh |
|---|---:|---:|
| Chuẩn bị đến hình đầu, giây | 7,288 | 3,764 |
| Thời gian từ hình đầu đến hình cuối, giây | 8,320 | 59,827 |
| Hình cấp / xử lý / bỏ do tải | 209 / 209 / 0 | 1.794 / 1.783 / 11 |
| Số mẫu đọc xem trước | 208 | 1.783 |
| Mẫu xem trước mỗi giây | 24,88 | 29,79 |
| FPS xử lý trung vị | 25,01 | 29,95 |
| Theo dõi, p50 / p95, ms | 18,84 / 25,58 | 20,92 / 34,67 |
| Từ hình cuối tới kết quả, p50 / p95, ms | 1.249 / 2.989 | 989 / 1.400 |
| Đoạn có chữ / suy luận / mất do tải | 3 / 3 / 0 | 13 / 14 / 0 |
| Đỉnh RAM tiến trình đo, MiB | 1.047,0 | 562,8 |

Lượt lặp lại cùng hai nguồn và cách cấp hình sau khi dùng chung lớp phát lại với kiểm thử giao diện cho kết quả sau.

| Chỉ số lượt 2 | VLR phần 5 · tiếng Việt | CDC PSA · tiếng Anh |
|---|---:|---:|
| Chuẩn bị đến hình đầu, giây | 5,209 | 3,151 |
| Hình cấp / xử lý / bỏ do tải | 209 / 209 / 0 | 1.794 / 1.794 / 0 |
| Số mẫu đọc xem trước | 209 | 1.794 |
| Mẫu xem trước mỗi giây | 25,00 | 29,97 |
| Từ hình cuối tới kết quả, p50 / p95, ms | 1.161 / 2.366 | 795 / 890 |
| Đoạn có chữ / suy luận / mất do tải | 3 / 3 / 0 | 13 / 14 / 0 |
| Đỉnh RAM tiến trình đo, MiB | 1.044,6 | 575,8 |

Với cả hai lượt, tốc độ nguồn bằng số khoảng liên tiếp (số hình trừ một) chia thời gian từ hình đầu đến hình cuối. Tốc độ đọc xem trước bằng tốc độ nguồn nhân tỷ lệ số mẫu đọc được trên số hình đã cấp. Tính lại từ số đếm gốc theo cách này để không bỏ qua thời gian hiển thị hình cuối. Tốc độ xử lý trung vị được đo riêng bằng cửa sổ trượt.

Khi thử nạp mô hình muộn ở cùng chu kỳ đọc, lượt Việt bỏ 7 hình và lượt Anh bỏ 59 hình. Chuẩn bị trước khi mở nguồn giảm số hình mất đầu phiên trong các lượt này, đổi lại phải đợi lúc bật. Tệp phân tích vẫn nạp theo chuyển động để tránh tốn RAM khi không có người nói. Chưa xác nhận mục tiêu 25–30 FPS trên camera vật lý.

## Bộ nhớ và phạm vi kết luận

Ở video 249,268 giây, đỉnh bộ nhớ thường trú của tiến trình con là 605,5 MiB. Mẫu cuối mỗi khoảng 10% tiến độ lần lượt là 422,7 · 367,7 · 324,6 · 323,4 · 309,2 · 365,4 · 309,9 · 341,4 · 345,2 · 329,4 MiB. Không thấy chuỗi tăng liên tục trong lượt này. Phép đo chưa loại trừ rò rỉ khi chạy nhiều giờ. Giá trị đỉnh lấy từ working set của Windows, không cộng VRAM, bộ nhớ hệ thống dùng chung hay tiến trình giao diện.

[Hướng dẫn tái lập](TEST_REPORT.md) mô tả cách kiểm tra nguồn, chạy phép đo và đọc số liệu. Dữ liệu tổng hợp chỉ giữ thông tin kỹ thuật và số đếm, không chứa câu nhận diện, video hoặc đường dẫn cá nhân.

## Độ phản hồi khi đang phân tích

[scripts/ui_probe.py](../scripts/ui_probe.py) tạo các thành phần Qt với plugin `offscreen` ở 1290×800, không gọi hàm khởi động desktop. Sau lần xem trước đầu tiên, phép đo bấm **Phân tích từ đầu**, xử lý sự kiện, vẽ lại toàn bộ giao diện vào bộ nhớ mỗi khi có ảnh mới, kiểm tra số dòng phụ đề và đóng bộ thử. Ghi thời gian giữa các tín hiệu của một bộ định giờ Qt riêng có chu kỳ yêu cầu 16 ms. Vì có cả thời gian vẽ và ảnh hưởng bộ lập lịch Windows, đây chỉ là chỉ báo mức độ phản hồi của luồng giao diện.

| Phép đo CPU | VLR phần 5 · tiếng Việt | CDC PSA · tiếng Anh |
|---|---:|---:|
| Từ bấm phân tích đến kết thúc | 11,683 s | 35,542 s |
| Số lần bộ định giờ phát tín hiệu | 723 | 2.042 |
| Khoảng cách p50 / p95 / lớn nhất | 16,12 / 25,81 / 67,40 ms | 16,26 / 32,26 / 69,94 ms |
| Khoảng cách vượt 100 ms | 0 | 0 |
| Số lần dựng lại hình / số dòng | 99 / 2 | 753 / 10 |
| Thời gian vẽ p50 / p95 | 12,33 / 14,35 ms | 13,79 / 20,38 ms |
| RSS giao diện lớn nhất quan sát được | 91,3 MiB | 91,8 MiB |
| Tổng RSS hai tiến trình lớn nhất quan sát được | 1.111,0 MiB | 624,2 MiB |

Tổng RSS được lấy xấp xỉ mỗi 250 ms, có thể tính trùng trang dùng chung và bỏ sót đỉnh rất ngắn. Số liệu ở bảng này là lượt riêng, khác lượt đo riêng tiến trình nhận diện. Không đo độ trễ từ chuột, tốc độ màn hình, thời gian khởi động ứng dụng hay hoạt động webcam. Số đoạn của video có thể khác nhánh trực tiếp do quy tắc cắt đoạn.
