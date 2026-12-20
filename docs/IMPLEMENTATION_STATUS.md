# Trạng thái triển khai

Cập nhật 19/12/2026. Đã có mã nguồn Python/C++20, thư viện dùng chung có thể biên dịch lại, giao diện, hai mô hình đọc lời thật và một điểm vào từ mã nguồn. Đã xác minh toàn bộ đường phân tích video tới phụ đề. **Phần nghiệm thu bằng cửa sổ desktop và camera vật lý vẫn chờ**, theo yêu cầu không mở sẵn ứng dụng hoặc thiết bị.

Dùng `PENDING` cho phần chưa chạy, `IN_PROGRESS` khi đang xử lý, `IMPLEMENTED` khi đã có mã hoặc tài liệu, `TESTED` cho phạm vi đã kiểm tra thực tế, `BLOCKED` cho vướng mắc ngăn tiếp tục và `FAILED` cho kiểm thử còn lỗi. Không gán kết quả của nguồn mô phỏng cho thiết bị vật lý.

| Giai đoạn | Trạng thái | Bằng chứng và giới hạn |
|---|---|---|
| 01 · Môi trường | TESTED | [Khảo sát](ENVIRONMENT_REPORT.md) xác nhận Windows, CPU, GPU, trình biên dịch, thư viện, mô hình và tên thiết bị. Không kích hoạt camera |
| 02 · Khả thi mô hình | TESTED | [Đánh giá](MODEL_EVALUATION.md) và [số đo](BENCHMARK_REPORT.md) cho VietLip SO17 và Auto-AVSR INT8. Hai adapter đều tạo lời chỉ từ hình |
| 03 · Kiến trúc | IMPLEMENTED | [Hợp đồng ABI, IPC và vòng đời](ARCHITECTURE.md), [lý do chọn công nghệ](TECHNOLOGY_DECISIONS.md). Kiểm tra từng thành phần tại 05–09 |
| 04 · Khởi tạo | TESTED | Xác minh cờ Python, 35 wheel và ràng buộc, mở rộng ngoại tuyến trong thư mục thử, biên dịch lại DLL không tạo chương trình đóng gói |
| 05 · Native | TESTED | [C++](../cpp/src/) gồm hàng đợi, phần cứng, tên camera, chuẩn hóa, căn và cắt môi, đạo hàm. Đã kiểm tra ABI, copy, đồng thời và bộ nhớ |
| 06 · Nhận diện | TESTED | MediaPipe, CTC Việt và Anh, decoder kết hợp, [nhận diện câu ngắn](SHORT_PHRASES.md), đoạn theo PTS, lỗi đầu vào và chuyển về CPU |
| 07 · Giao tiếp | TESTED | [ctypes](../python/lipvision/native.py), [vùng nhớ chung](../python/lipvision/transport.py), hủy, kết thúc, lỗi tiến trình con và mất tiến trình cha |
| 08 · Giao diện | TESTED | 10 trang Qt ngoài màn hình, hai cỡ cửa sổ và hai bảng màu. Tình trạng hiển thị Windows thật ghi riêng bên dưới |
| 09 · Tích hợp | TESTED | Video MP4 và WebM, nhánh trực tiếp nhận video phát theo PTS, trình sửa, phụ đề, cấu hình, SQLite, hiệu năng và chẩn đoán. Loại trừ camera vật lý |
| 10 · Tối ưu | TESTED | Đo trên CPU và DirectML, tải khi cần, kiểm tra khung bỏ, RAM và chu kỳ sự kiện Qt. [Dữ liệu từng lượt](../benchmarks/results.json) |
| 11 · Kiểm thử | TESTED | [140/140 bài đạt](TEST_REPORT.md), không bỏ qua bài nào ở lượt tổng hợp. Phép đo ngoài unittest được ghi riêng |
| 12 · Bàn giao | IMPLEMENTED | [Hướng dẫn chạy một lệnh](../README.md), [hướng dẫn thêm mô hình](MODEL_ADAPTERS.md), [giới hạn](KNOWN_LIMITATIONS.md), [nguồn và điều kiện sử dụng](../THIRD_PARTY_NOTICES.md), [nhật ký](CHANGELOG.md) |

## Phạm vi còn mở

| Hạng mục | Trạng thái | Ghi chú |
|---|---|---|
| Điểm vào [run.py](../run.py) | IMPLEMENTED | Kiểm tra riêng các bước tìm Python, dựng thư viện, nạp lõi và khởi tạo thành phần Qt. Không gọi luồng mở cửa sổ |
| Trình điều khiển camera vật lý | IMPLEMENTED | Mở bằng OpenCV MSMF khi bấm bật, dừng và thu hồi, theo dõi trạng thái. Kiểm tra lỗi bằng thiết bị thay thế và video |
| Nghiệm thu phiên desktop thật, quyền camera, FPS và tương tác phần cứng | PENDING | Chưa chạy theo phạm vi người dùng yêu cầu. Không có kết luận đạt 25–30 FPS với webcam |
| Kiểm tra nhiều giờ, nhiều cấu hình Windows, bộ tiếng Việt có nhãn thủ công độc lập | PENDING | Không suy rộng từ mẫu ngắn hoặc máy thử hiện tại |

Không có phép thử còn thất bại trong bộ đã chạy. Không tạo bộ cài đặt, không tạo bản .exe và không thiết lập chạy tự động. Trọng số và thư viện tải riêng ở máy thử nằm ngoài phần mã nguồn theo [.gitignore](../.gitignore).
