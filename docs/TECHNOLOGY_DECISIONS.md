# Lựa chọn công nghệ

| Hạng mục | Chọn | Lý do và giới hạn |
|---|---|---|
| Nền tảng | Windows x64, CPython 3.12 | Máy đã có 3.12. Khóa wheel theo nền tảng giúp kiểm tra lặp lại. Launcher chọn lại khi py mặc định trỏ sang 3.13 |
| Môi trường | pip download và thư mục import riêng | Không cài toàn cục, không cần kích hoạt venv, không tạo trình chạy .exe. Kiểm tra SHA-256. Chỉ dùng wheel có bố cục đã kiểm tra |
| Native | g++ UCRT64, C++20, DLL, ctypes | Máy thiếu MSVC, có MinGW. Dùng đường dẫn tương đối để hỗ trợ tên Unicode. Không chạy trình dò biên dịch CMake có thể sinh chương trình thử. CMakeLists dành cho nhà phát triển |
| Phân chia | Python điều phối, C++ xử lý bộ đệm, mốc, ảnh và số học | Không phụ thuộc ABI C++ của CPython hoặc NumPy. Lõi nhận và trả dữ liệu bộ nhớ liên tục |
| Camera | Windows Media Foundation và OpenCV | Liệt kê qua MF không kích hoạt thiết bị, OpenCV dùng CAP_MSMF. Cần nghiệm thu trên camera thật |
| Video | PyAV | Có thể chọn chính xác stream, đọc PTS và tua. Không cần tiến trình FFmpeg con hoặc thay đổi PATH |
| Theo dõi | MediaPipe Tasks Face Landmarker | Mốc môi dày và ma trận khuôn mặt. Giảm cạnh ảnh đưa vào detector khi máy chậm. Giữ ảnh xử lý cho bước cắt |
| Tiếng Việt mặc định | [VietLip SO17](https://github.com/ntthienphuc/Vietlip/releases/tag/vietlip-1.10.5-so17), PyTorch CPU FP32 và SentencePiece | Bản phát hành có trọng số dùng hình ảnh, đúng từ vựng và chạy được trên máy. Chỉ chấp nhận bộ ba mã băm cố định. Đọc tensor bằng weights_only và mmap. Không chạy mã Python từ dự án tải về. CTC là mặc định, có tùy chọn giải mã kết hợp |
| Tiếng Anh | [Auto-AVSR INT8](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx), ONNX Runtime DirectML | Một gói có CPU lẫn GPU. CPU mặc định do khởi tạo ngắn và thời gian cả video gần bằng hai lượt DirectML. Có thể chọn thiết bị 0 hoặc 1. Chỉ số này không ánh xạ theo thứ tự NVML |
| Điều phối | Tiến trình riêng, bộ đệm chia sẻ, luồng đọc và luồng suy luận | Hạn chế sao chép qua IPC, tránh khóa UI khi decoder treo. Không cần dịch vụ, socket, GPU riêng hoặc thread pool bổ sung |
| Desktop | PySide6 Essentials, Qt Widgets, QPainter | UI tiếng Việt, biểu đồ vẽ từ mẫu đo. Không cần WebView, điện thoại, QtCharts hoặc GPU 3D |
| Lưu trữ | JSON, SQLite, xuất UTF-8 | Không máy chủ và không tự động lưu phiên |
| Đo hiệu năng | psutil, đồng hồ đơn điệu, NVML khi khả dụng | Chỉ dùng số thực đo. GPU tích hợp có thể không có API đo phù hợp |
| Kiểm thử | unittest, Qt offscreen, benchmark không giao diện | Tôn trọng yêu cầu không mở sẵn ứng dụng, không dùng camera thật và không tạo executable |

Hai runtime nhận diện phục vụ hai dạng trọng số khác nhau. Chuyển mô hình Việt gần 1 GB sang ONNX hay lượng tử hóa sẽ cần kiểm chứng độ tương đương và có thể làm tăng RAM khi chuyển đổi. Không huấn luyện hay chuyển đổi. Bản PyTorch trên máy thử là bản CPU. Bản ONNX tiếng Anh dùng INT8 do bên phát hành đã chuyển sẵn.

Kênh sự kiện qua pipe trên Windows bị từ chối trong môi trường thử hạn chế. Mã hiện tại dùng hai vùng nhớ chia sẻ hữu hạn riêng cho ảnh và sự kiện. Python có thể tạo đối tượng đồng bộ nội bộ của multiprocessing. Ứng dụng không mở cổng mạng. Qt chính chỉ lấy dữ liệu sẵn có, không đợi khóa do tiến trình con giữ.

Các gói sounddevice và matplotlib là phụ thuộc khai báo của MediaPipe. LIPVISION không khởi tạo luồng microphone, xử lý tín hiệu âm thanh hoặc sử dụng dịch vụ nhận dạng từ âm thanh. Toàn bộ bộ nhớ đệm riêng nằm dưới `.work/`. pip, Python và trình biên dịch có thể dùng thư mục tạm của hệ điều hành trong quá trình chuẩn bị.
