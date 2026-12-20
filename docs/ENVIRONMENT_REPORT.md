# Môi trường phát triển

Khảo sát ngày 19/12/2026 bằng PowerShell, CIM, Python, Win32, nvidia-smi và danh mục gói MSYS2. Thư mục dự án ban đầu trống. Không thấy kho Git hay chỉ dẫn AGENTS.md ở thư mục làm việc. Không thay đổi Windows, trình điều khiển hoặc các môi trường Python khác.

| Thành phần | Quan sát ban đầu | Quyết định |
|---|---|---|
| Hệ điều hành | Windows 11 Home Single Language 10.0.26300 x64, PowerShell 5.1 | Chạy từ mã nguồn trên Windows x64 |
| CPU | AMD Ryzen 5 7535HS, 6 nhân, 12 luồng | Giới hạn số luồng suy luận, mặc định CPU |
| SIMD | IsProcessorFeaturePresent báo SSE2, SSE3, SSSE3, SSE4.1/4.2, AVX, AVX2. Không báo AVX-512F | Không yêu cầu AVX2 trong ABI |
| RAM | Windows thấy 7.19 GiB, còn khoảng 766 MiB lúc khảo sát. Ổ D còn khoảng 114.7 GiB | Hàng đợi hữu hạn, nạp một mô hình theo nhu cầu |
| GPU tích hợp | AMD Radeon Graphics, 32.0.11038.9002. CIM báo 512 MiB, không gồm toàn bộ bộ nhớ chia sẻ | Có thể thử DirectML, kiểm tra provider thực tế |
| GPU rời | RTX 4050 Laptop, driver 537.70 (31.0.15.3770), 6141 MiB theo nvidia-smi. Số AdapterRAM 32 bit của CIM không tin cậy với card này | Có thể đọc tải và VRAM NVIDIA. Không suy ra GPU nào đang chạy ONNX từ tên thiết bị |
| Runtime | Có DirectML.dll, OpenCL.dll và nvcuda.dll. nvidia-smi báo mức CUDA 12.2. Không thấy nvcc, CUDA Toolkit, cuDNN hay OpenVINO qua các đường dẫn và gói đã kiểm tra | ONNX Runtime có CPU và DirectML, không cài CUDA |
| Python | python trên PATH là 3.12.10 x64 (pip 25.0.1, Tk). py mặc định là 3.13.7 (pip 25.2) | CPython 3.12, thư viện riêng trong dự án |
| Gói đã có | 3.12 chỉ có pip. 3.13 có NumPy 2.4.3, Pillow 11.3.0, protobuf và các gói web. Cả hai thiếu MediaPipe, ONNX Runtime, OpenCV, PySide6 và PyTorch | Khóa phiên bản wheel và SHA-256 trong requirements.txt |
| Môi trường khác | Thấy 8 tệp pyvenv.cfg ở một cấp dự án lân cận. Có môi trường riêng chứa PySide6 6.12, PyAV 16.1, OpenCV, Torch, NumPy, psutil. Không thấy conda hay venv đang kích hoạt | Không mượn hoặc sửa môi trường dự án khác |
| Native | Không thấy MSVC qua vswhere hoặc PATH, không thấy Clang. MSYS2 UCRT64 có g++ 16.2.0, CMake 4.4.3, Ninja 1.13.2 tại C:\msys64\ucrt64\bin ngoài PATH | Gọi g++ trực tiếp bằng đường dẫn đầy đủ, chỉ tạo thư viện dùng chung |
| Đa phương tiện | FFmpeg 9.0.2 và các header libav có trong UCRT64, không thấy Qt SDK riêng | PyAV đọc luồng hình và PTS, OpenCV cho camera, PySide6 Essentials cho Qt |
| Quản lý gói | Có pip, winget và MSYS2. Không tìm được vcpkg, Conan, uv, Chocolatey, Scoop hoặc MSBuild trong PATH | Không dùng trình cài đặt hệ thống |
| Camera | CIM liệt kê Integrated Camera trạng thái OK. ConsentStore mức chung báo Allow | Chưa kiểm tra mở thiết bị hay FPS thật, chỉ mở khi bấm bật trong giao diện |
| Trọng số | Không tìm thấy trong dự án hoặc bộ nhớ đệm mặc định Hugging Face, Torch Hub và MediaPipe đã kiểm tra | Đối chiếu nguồn và mã băm trong MODEL_EVALUATION.md |

Phạm vi tìm kiếm gồm PATH, trình khởi chạy Python, đường dẫn cài đặt phổ biến, metadata gói và các bộ nhớ đệm trên. Không quét tài liệu cá nhân hoặc toàn bộ ổ đĩa. Sự có mặt của DLL không chứng minh phần cứng hỗ trợ mọi toán tử.
