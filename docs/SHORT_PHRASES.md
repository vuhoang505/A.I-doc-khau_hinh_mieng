# Lời chào và câu ngắn

Ngày 19/12/2026 · [Cách sử dụng](../README.md) · [Số liệu theo nhóm](../benchmarks/short_results.json) · [Mốc cắt và SHA-256](../benchmarks/short_samples.json)

## Khi camera hiện sai chữ

1. Kiểm tra ô **Nhận diện** trước khi bật camera. **Tiếng Việt · VietLip** đọc tiếng Việt. **Tiếng Anh · Auto-AVSR** đọc tiếng Anh. Mỗi lần đọc dùng một mô hình. Nếu cần đổi, tắt camera rồi chọn lại. **Chỉ đo môi** không sinh chữ.
2. Bật **Câu ngắn**. Đợi ứng dụng báo đủ điều kiện. Nhìn thẳng, để môi thấy rõ và nói trọn câu. Dừng môi một nhịp sau mỗi câu. Khi cần, bấm **Chốt câu** sau khi nói xong. Bấm giữa từ có thể mất phần cuối.
3. Nếu có gợi ý, bấm **Đổi cách đọc…** để thay dòng mới nhất trong khi vẫn đọc. Chọn **Gốc** để trả lại lời ban đầu. Với các dòng trước, dùng **Phụ đề → Sửa** sau khi kết thúc phiên. Bản JSON và lịch sử phân biệt lời gốc, phương án khác và phần người dùng sửa.
4. **Cần xem lại** xuất hiện khi có cách đọc cạnh tranh hoặc điểm thô thấp. Ngưỡng chỉ dùng để nhắc kiểm tra. Mô hình vẫn có thể đọc sai khi không có cảnh báo.

## Kết quả chính

Tắt và bật **Câu ngắn** trên cùng các quan sát môi. Dùng CPU, mức Cân bằng, bộ giải mã CTC. Cột **Đúng** chỉ tính câu đầu tiên khớp toàn bộ nhãn sau chuẩn hóa. **Kể cả gợi ý** tính thêm trường hợp có một dòng và một trong tối đa hai gợi ý khớp. Các lượt thử lại và đổi nhịp dùng lại cùng dữ liệu.

| Nội dung | Số mẫu | Đúng khi tắt → bật | Kể cả gợi ý khi bật | Trống khi tắt → bật |
|---|---:|---:|---:|---:|
| “xin chào” | 21 | 5 → 8 | 8 | 10 → 0 |
| Cụm tiếng Việt khác | 15 | 2 → 2 | 4 | 0 → 0 |
| “hello”, giả định 15 hình/giây | 30 | 8 → 14 | 15 | 13 → 9 |
| “stop” và “well”, cùng nhịp | 60 | 3 → 3 | 7 | 30 → 16 |

Trong 9 lần ứng dụng **hiện sai chữ** với từ “hello”, bản bật sửa đúng 3 lần. Trên ba lượt này, bản tắt cho kết quả lần lượt “YOU”, “CAN” và “KNOW”. Ngoài ra, mô hình đọc đúng thêm ba mẫu từng bị bỏ trống. Với “xin chào”, cả ba lần tăng thêm đều từ kết quả trống. Sáu lần trước đã hiện sai chữ trên đoạn cắt sát vẫn sai. Cả hai ngôn ngữ giữ được các lời chào đã khớp ở lượt tắt.

- Với 16 đoạn “xin chào” dài 320–580 ms, số khớp tăng từ 0 lên 3. Năm đoạn 840–920 ms đều khớp ở cả hai cấu hình. Các đoạn khác nhau cả về người nói và bối cảnh, không thể quy chênh lệch này hoàn toàn cho tốc độ phát âm.
- Trong 15 cụm tiếng Việt khác, số lần đọc nhầm nguyên câu thành “xin chào” giảm từ 2 xuống 1. Nếu tính cả các dòng dài hơn có chứa cụm đó, số lần tăng từ 3 lên 4. Chẳng hạn “chào các bạn” có thể bị đọc sai. Không có lượt nào trong 60 mẫu tiếng Anh đối chứng bị ghi thành “hello” ở phép đo chính.
- Bản bật tạo nhiều dự đoán hơn. Trên nhóm tiếng Việt mục tiêu còn 13 câu sai trong 21 lần thử. Với “hello” còn 7 câu sai và 9 lần không ra chữ trong 30 lần thử. Kết quả này không dự đoán được độ chính xác với người đang dùng camera.

## Ảnh hưởng của khoảng nghỉ và ngữ cảnh

Trong bài có khoảng nghỉ, lặp ảnh đầu 600 ms và ảnh cuối 1.000 ms ở nhịp 40 ms để bộ tách đoạn tự phát hiện lúc dừng. Đây là phép thử ảnh đứng yên ở biên. Không có thao tác mở webcam hay dùng micro. Bài này không mô phỏng đầy đủ thay đổi ánh sáng, rung đầu hay mất khung hình.

| Phép thử | Đúng khi tắt → bật | Kể cả gợi ý khi bật | Đã hiện sai và được sửa đúng |
|---|---:|---:|---:|
| “xin chào” có khoảng nghỉ | 5 → 6 trên 21 | 7 | 1/16 |
| Cũng có khoảng nghỉ, đưa tất cả ảnh gốc 23–59 FPS vào bộ theo dõi | 5 → 6 trên 21 | 7 | 1/16 |
| “hello” có khoảng nghỉ, giả định 15 FPS | 5 → 13 trên 30 | 14 | 6/16 |
| “hello”, giả định 25 FPS | 5 → 10 trên 30 | 11 | 0/5 |
| Năm từ đầu tiếng Việt bắt đầu bằng “xin chào” | 3 → 7 trên 16 | 7 | 4/13 |

Các kết quả có đánh đổi. Với khoảng nghỉ, nhóm “stop” và “well” giảm từ 5 xuống 3 câu đúng trên 60. Tổng số lỗi từ trên 21 lời chào Việt có khoảng nghỉ tăng từ 30 lên 31 mặc dù có thêm một câu khớp trọn vẹn. Một số kết quả có thêm từ. Bài năm từ lấy 18 phần mở đầu có mốc thứ năm, trong đó 16 bắt đầu bằng lời chào. Hai đoạn còn lại đều sai ở cả hai chế độ.

### Thử với mốc 60 FPS

Một phép thử bổ sung dùng lại 16 đoạn đã chọn, tám đoạn mỗi ngôn ngữ. Ở mỗi mốc 1/60 giây, lấy ảnh thật gần nhất và giữ khoảng nghỉ như trên. Trong tám đoạn đầu, ảnh đi qua đường chuyển màu của lớp Camera với nguồn thay thế, chặn thiết bị vật lý. Các lượt so sánh đưa ảnh trực tiếp đến bộ theo dõi ở mức Cao. Mốc thời gian được mô phỏng. Chưa kiểm tra được chi tiết ảnh ở 1080p hay khả năng thu 60 hình khác nhau mỗi giây của máy.

Giữ mọi mốc cho 8/16 câu khớp. Bỏ các lần lặp cùng ảnh trong vòng 80 ms cho 9/16, lấy mẫu 25 Hz cho 7/16 và giữ cách một khung cho 9/16. Hai phương án đạt 9 đều làm sai hai mẫu từng đúng. Do mẫu ít, lựa chọn có chủ đích và nguồn vốn có nhịp thấp hơn, ứng dụng không tự ép camera sang nhịp mới. Xem mục `timing_replay_60hz` trong [kết quả thử](../benchmarks/short_regression.json).

## Thời gian xử lý

Trung vị thời gian suy luận trên mỗi mẫu có đoạn được đưa vào mô hình tăng từ 284 lên 395 ms ở lượt tiếng Việt chính và từ 138 lên 565 ms ở lượt tiếng Anh chính. Các nhóm có số đoạn hợp lệ khác nhau. Một số lượt chạy cùng tác vụ kiểm thử khác trên máy. Không tính thời gian nạp mô hình, theo dõi mặt hoặc đợi ngắt câu vào các số này.

## Đếm lỗi

Dùng [cùng hàm khoảng cách chỉnh sửa](../scripts/benchmark.py) cho từng đoạn, rồi cộng số lần chèn, xóa và thay thế trước khi chia tổng số từ hoặc ký tự tham chiếu. Giữ dấu tiếng Việt, chuẩn hóa Unicode NFC, bỏ khác biệt hoa thường và dấu câu ngoài từ. CER bỏ khoảng trắng. WER có thể vượt 100% do từ chèn. Cả hai chỉ số chỉ xét lựa chọn đầu.

| Phép thử | Lỗi từ khi tắt → bật / tổng | Lỗi ký tự khi tắt → bật / tổng |
|---|---:|---:|
| “xin chào” | 32 → 27 / 42 | 108 → 88 / 147 |
| “xin chào” có khoảng nghỉ | 30 → 31 / 42 | 96 → 98 / 147 |
| 15 cụm tiếng Việt khác | 25 → 27 / 43 | 77 → 79 / 135 |
| “hello” | 24 → 18 / 30 | 105 → 75 / 150 |
| “hello” có khoảng nghỉ | 30 → 19 / 30 | 122 → 80 / 150 |
| “stop” và “well” | 60 → 62 / 60 | 220 → 210 / 240 |
| Năm từ đầu có lời chào Việt | 24 → 21 / 80 | 73 → 63 / 295 |

## Nguồn và cách đọc kết quả

- [VLR](https://zenodo.org/records/19709456) gồm 36 tệp ở phần 4. Dùng mốc từ trong CSV lấy hai hoặc ba từ đầu. Nhãn tạo tự động, có thể sai. Một số đoạn được cắt giữa lúc người nói đang tiếp tục câu. Lượt thường lấy mẫu tối đa 25 Hz trước bước theo dõi. Lượt `--native-rate` giữ nhịp gốc trong phần nói.
- [MIRACL-VC1](https://abenhamadou.github.io/miraclvc1/) gồm 90 chuỗi ảnh màu của 15 người, ba từ, mỗi từ hai lần. Không có mốc thời gian riêng cho từng JPEG nên thử hai giả định về nhịp ảnh. [Nguồn, ghi công và điều kiện nghiên cứu](../THIRD_PARTY_NOTICES.md).
- Tổng cộng 126 đầu vào khác nhau. Các nhóm `dev` và `check` phục vụ chọn cách giải mã. Nhóm `repeat` được xem sau, có thể lặp người nói hoặc cùng loạt video. Trong nhóm này, “xin chào” tăng từ 1 lên 2 trên 7, “hello” giữ 5 trên 15. Đã rà lại quy tắc tách đoạn sau khi xem kết quả. Không coi đây là đánh giá độc lập. Chưa xác định có trùng nguồn huấn luyện của trọng số hay không.
- [Bộ đo](../scripts/evaluate_short.py) cho hai cấu hình cùng dãy quan sát. Mỗi cấu hình tự tách đoạn theo quy tắc của mình. Nhãn chỉ được đọc để chấm sau khi cả hai đã trả kết quả. Cả hai cùng dùng bộ theo dõi mới nên bật/tắt không tương đương đối chiếu mọi thay đổi với bản phát hành trước. Không dùng bảng câu chào trong ứng dụng, không huấn luyện và không dùng âm thanh.
- Các lần thử với ảnh lật ngang cho 8/36 cụm tiếng Việt khớp trọn vẹn so với 10/36 ở hướng ban đầu trong lúc phát triển. Đường nhận diện giữ nguyên hướng ảnh.
- [Kiến trúc](ARCHITECTURE.md) mô tả cách phân đoạn và tính điểm. [Báo cáo kiểm thử](TEST_REPORT.md) có lệnh tái lập dành cho phát triển. [Đối chiếu video dài](BENCHMARK_REPORT.md) dùng nguồn riêng, không cộng vào 126 mẫu này.
