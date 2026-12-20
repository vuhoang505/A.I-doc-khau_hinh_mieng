# Nhật ký LIPVISION

## 19/12/2026 · Câu ngắn

- Đưa lựa chọn tiếng Việt, tiếng Anh và chế độ chỉ đo môi ra màn hình camera và video. Đổi ngôn ngữ trong Cài đặt chọn mô hình tương thích khi có tệp trên máy.
- Giữ thêm phần đầu câu, xét cả độ tròn của môi, loại hình đứng yên ở hai đầu và cho phép chốt câu khi camera đang bật. Bảo vệ phần khép môi chậm và xóa dấu chuyển động còn sót khi chốt hoặc tiếp tục đọc.
- Xếp lại các chuỗi CTC tiếng Việt bằng bộ giải mã VietLip có sẵn. So sánh một số nhịp nói từ cùng chuỗi ảnh với Auto-AVSR tiếng Anh. Không thêm danh sách câu trả lời dựng sẵn.
- Cảnh báo **Cần xem lại** khi có nhiều cách đọc hoặc điểm thấp. Cho chọn **Đổi cách đọc…** ngay khi camera đang bật. Xóa gợi ý cũ sau lỗi hoặc kết quả trống. Giữ bản gốc và tối đa hai phương án khác trong lịch sử và JSON.
- Bổ sung [đối chiếu câu ngắn](SHORT_PHRASES.md), các bài thử trực tiếp bằng nguồn hình thay thế và kiểm tra khác biệt khi câu nói có khoảng nghỉ.

## 19/12/2026 · Bản mã nguồn đầu tiên

### Triển khai

- Khảo sát Windows, Python, CPU, bộ nhớ và hai GPU. Chọn MinGW-w64, Python 3.12, PySide6 và các runtime phù hợp. Gom chuẩn bị môi trường, biên dịch lõi dùng chung và khởi động vào [một lệnh](../README.md).
- Tạo ABI C cho lõi C++20. Thêm hàng đợi vòng, số khung bị bỏ, lấy tên camera qua Media Foundation, căn ảnh theo mốc mặt, cắt miệng, chuẩn hóa, đo MAR và đạo hàm.
- Tích hợp PyAV chỉ đọc hình và OpenCV cho camera chủ động. Thêm theo dõi MediaPipe, kiểm tra chất lượng, lấy mẫu 25 Hz, chia đoạn và ngắt khi mất dấu hoặc có nhiều mặt.
- Kiểm chứng VietLip SO17 tiếng Việt trên CPU và Auto-AVSR INT8 tiếng Anh trên CPU, DirectML. Thêm bộ chuyển đổi thống nhất, mã băm tệp, giới hạn nguồn tải, nạp và giải phóng theo phiên.
- Xây dựng 10 màn hình Qt tiếng Việt với hai bảng màu. Thêm phát, tua, tốc độ, hủy, phóng đại môi, mốc mặt, biểu đồ, góc đầu, hiệu năng, chẩn đoán và thiết lập thiết bị.
- Thêm phụ đề theo mốc thời gian, chỉnh sửa và phục hồi bản gốc, kết nối lại video, sao chép, xuất TXT/SRT/VTT/JSON, mở lại JSON và lịch sử SQLite khi người dùng chọn lưu.

### Điều chỉnh qua kiểm thử

- Dùng vùng nhớ chung riêng cho ảnh xem trước và sự kiện thay cho kênh Pipe bị chặn. Bổ sung giới hạn hàng đợi, cơ chế hủy và phát hiện tiến trình cha kết thúc.
- Tránh nạp bộ nhận diện khi chỉ xem trước, khi tệp không có chuyển động hợp lệ hoặc khi chỉ đo môi. Nạp trước nguồn trực tiếp sau lệnh bật để giảm mất hình đầu phiên. Điều chỉnh chu kỳ đọc theo tác vụ, chỉ lấy chỉ số NVML khi mở trang hiệu năng.
- Giữ mốc theo PTS, khởi tạo lại bộ theo dõi sau khi tua, tránh cắt đuôi quá ngắn ở cuối video, tách số hình ngoài nhịp lấy mẫu khỏi số bỏ do quá tải.
- Bảo vệ bản nháp khi tệp hỏng hoặc không có chữ, kiểm tra giới hạn bản lưu khi đọc và ghi, xử lý metadata không hợp lệ. Thêm lớp chữ trên hình trực tiếp tự ẩn và thu hồi tài nguyên hộp thoại.
- Ghi nhận phép đo CPU, DirectML, độ trễ, bộ nhớ, WER/CER theo từng nguồn và thời gian phản hồi Qt. Hiệu chỉnh cách tính số mẫu xem trước trên mỗi giây nguồn theo số khoảng giữa các hình.

### Kiểm chứng và bàn giao

- 109 bài kiểm thử đạt trong lần phát hành đầu tiên. Xem [số kiểm thử hiện tại](TEST_REPORT.md). [Báo cáo hiệu năng](BENCHMARK_REPORT.md) và [tệp số đo](../benchmarks/results.json) tách kết quả theo mô hình và loại nguồn.
- Không mở ứng dụng desktop, bật camera vật lý, tạo bộ cài hoặc chương trình .exe. Xem [các giới hạn nghiệm thu](IMPLEMENTATION_STATUS.md) và [điều kiện sử dụng tài nguyên](../THIRD_PARTY_NOTICES.md).
