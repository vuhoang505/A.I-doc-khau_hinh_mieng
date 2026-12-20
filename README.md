# LIPVISION

Ứng dụng desktop tiếng Việt đọc khẩu hình từ camera hoặc video trên Windows. Lõi C++20 quản lý bộ đệm, căn chỉnh và đo chuyển động. Python kết nối MediaPipe, hai mô hình nhận diện đã huấn luyện, trình soạn phụ đề và giao diện Qt. Quá trình nhận diện chỉ dùng hình ảnh.

## Chạy bằng một lệnh

Cần Windows x64, CPython 3.12 x64 có pip và trình biên dịch C++20 như MSYS2 UCRT64 hoặc MSVC. Mở Terminal hoặc PowerShell tại thư mục chứa [run.py](run.py) rồi chạy lệnh duy nhất này.

```powershell
python run.py
```

Lệnh tự chọn CPython 3.12 x64, chuẩn bị thư viện riêng, biên dịch lại lõi C++ nếu cần và mở giao diện. Bạn không cần kích hoạt môi trường ảo, cài từng gói hay khởi động máy chủ. Camera vẫn tắt cho đến khi bạn bấm **Bật camera**. Đóng cửa sổ để kết thúc ứng dụng.

**Lần đầu chạy từ GitHub**, cần mạng để chuẩn bị thư viện và tải bộ điểm mốc. Kho mã nguồn không kèm trọng số AI. Trong **Kho mô hình**, chọn **VietLip SO17** cho tiếng Việt hoặc **Auto-AVSR** cho tiếng Anh, bấm **Tải mô hình**, sau đó **Kiểm tra và nạp thử** và **Sử dụng**. Nếu đã có đúng tệp, bạn có thể dùng **Nhập tệp**. Khi đủ tài nguyên, ứng dụng nhận diện ngoại tuyến.

## Thử “xin chào” và “hello”

1. Mở **Camera trực tiếp**. Trong ô **Nhận diện**, chọn **Tiếng Việt · VietLip** cho “xin chào” hoặc **Tiếng Anh · Auto-AVSR** cho “hello”. Giữ **Câu ngắn** bật. Nếu chọn **Chỉ đo môi**, ứng dụng sẽ không tạo phụ đề.
2. Bấm **Bật camera**, đợi thấy mặt và vùng môi đủ rõ rồi nói tự nhiên, trọn câu. Dừng môi một nhịp hoặc bấm **Chốt câu** ngay khi nói xong. Nút này gửi đoạn đủ điều kiện cho mô hình và giữ camera bật.
3. Khi thấy **Cần xem lại**, kiểm tra ngôn ngữ đang chọn. Nếu có **Đổi cách đọc…**, chọn phương án khác ngay khi camera đang bật. Chọn **Gốc** trong cùng ô để hoàn tác. Với các câu trước, tắt camera rồi vào **Phụ đề → Sửa** để chọn cách đọc hoặc nhập lời đúng. **Áp dụng** lưu thay đổi và **Bản gốc** khôi phục lời cùng mốc thời gian.

Mỗi phiên dùng một ngôn ngữ. Tắt camera trước khi đổi. Khi xem video, có thể chọn ngôn ngữ ngay trên màn hình video rồi bấm **Phân tích từ đầu**. Bấm phát chỉ xem trước. Lựa chọn nhận diện được lưu trên máy.

Nếu chữ sai, thử nói chậm vừa phải, không để hai câu dính nhau và chỉ chốt sau khi phát âm xong. Nếu không ra chữ, xem thông báo chất lượng bên dưới hình. Khi môi quá nhỏ, hãy tới gần hơn. Nếu báo lỗi mô hình, vào **Kho mô hình** để kiểm tra tệp. Xem [đối chiếu lời chào và các trường hợp còn sai](docs/SHORT_PHRASES.md).

![Tổng quan LIPVISION ở giao diện tối, chưa mở nguồn hình](docs/images/overview.png)

## Tạo phụ đề đầu tiên

1. Trong **Tổng quan**, bấm **Mở video** hoặc nhấn **Ctrl+O**. Chọn tệp bạn có quyền xử lý. Để thử tiếng Việt, có thể dùng mẫu kiểm thử cục bộ `.work/vlr-4.mp4` nếu còn trong bộ đệm. [Nguồn và điều kiện dùng mẫu](THIRD_PARTY_NOTICES.md).
2. Bấm phát để xem hình, kéo thanh thời gian để tua hoặc chọn tốc độ 0,25× đến 3×. Bấm **Phân tích từ đầu** để tạo lời. Tốc độ xem không thay đổi cách phân tích. **Hủy** giữ các đoạn đã nhận xong.
3. Bấm đúp vào đoạn trên dòng thời gian để xem lại. Trong **Phụ đề**, chọn **Sửa** để chỉnh lời và thời gian. **Bản gốc** khôi phục cả hai. **Đến đoạn** tua tới mốc tương ứng. Với bản JSON hoặc lịch sử vừa mở, dùng **Gắn video** để nối lại với tệp đang chọn.
4. Chọn **Xuất tệp**. TXT chứa lời, SRT và VTT có thời gian, JSON giữ cả bản gốc, điểm mô hình và chỉnh sửa để **Mở JSON** về sau. **Lưu lịch sử** lưu một bản văn bản riêng trên máy. Nếu chỉ xuất TXT, SRT hoặc VTT, cảnh báo khi đóng vẫn có thể xuất hiện để bảo vệ thông tin gốc.

Có thể xem các tệp MP4, MOV, M4V, 3GP, MKV, WebM, AVI, WMV, MPG, MPEG, TS và M2TS khi bộ giải mã hỗ trợ. Không nhận URL, danh sách phát hoặc nguồn mạng. Không phát tiếng, mở micro hay giải mã luồng âm thanh để nhận diện.

### Đọc trực tiếp

Vào **Camera trực tiếp**, chọn thiết bị, bấm **Bật camera** và chờ thông báo **Camera đang bật** trước khi nói. Bộ nhận diện được chuẩn bị trước khi mở thiết bị nên có thể cần vài giây. Giữ một người trong khung hình, nhìn gần thẳng vào ống kính, chiếu sáng đều và để môi không bị che. Nên dùng nguồn từ 25 hình/giây.

- **Tạm dừng đọc** vẫn giữ camera và phép đo. **Tiếp tục đọc** bắt đầu tích lũy hình cho đoạn mới.
- **Tắt camera** yêu cầu hoàn tất phần đang giải mã. **Ngắt ngay** có thể bỏ phần cuối. Nút dừng trên thanh đầu luôn có thể tiếp cận khi đổi trang.
- **Chuyển động môi** hiển thị vùng cắt, độ mở, chiều rộng, MAR, vận tốc, gia tốc, độ rung và góc đầu. **Hiệu năng** hiển thị FPS, hàng đợi, độ trễ và tài nguyên có thể đo được.
- Trong **Cài đặt**, chọn camera, độ phân giải, FPS, mức xử lý, ngôn ngữ, mô hình, sáng/tối và thư mục dữ liệu. Bấm **Lưu cài đặt** để áp dụng. Đổi thư mục không di chuyển lịch sử cũ.

## Mô hình và giới hạn

| Chọn trong Kho mô hình | Ngôn ngữ | Phần cứng | Tệp |
|---|---|---|---:|
| [VietLip SO17](https://github.com/ntthienphuc/Vietlip/releases/tag/vietlip-1.10.5-so17) | Tiếng Việt | PyTorch CPU, CTC hoặc giải mã kết hợp 3 nhánh | 973,8 MB |
| [Auto-AVSR LRS3 INT8](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx) | Tiếng Anh | ONNX Runtime CPU hoặc DirectML + CPU | 203,4 MB |
| Chỉ đo môi | Không tạo lời | Bộ điểm mốc MediaPipe trên CPU | 3,8 MB |

Mô hình Việt được dùng để thử nghiệm cục bộ, chưa xác nhận quyền phân phối lại trọng số. Bản tiếng Anh có điều kiện nghiên cứu phi thương mại. Xem [thông tin bên thứ ba](THIRD_PARTY_NOTICES.md) trước khi chia sẻ.

**Coi lời nhận diện là bản nháp.** Âm vị và thanh điệu khác nhau có thể trông giống nhau trên môi. Điểm log chưa được hiệu chuẩn thành xác suất đúng. Khi không thấy mặt, phát hiện nhiều mặt, hình quá mờ hoặc chuyển động quá ngắn, ứng dụng có thể để trống. Trên sáu clip Việt ngắn, CTC cho tỷ lệ lỗi từ 35,00% so với nhãn tự động, gồm một clip không có chữ. [Báo cáo đo](docs/BENCHMARK_REPORT.md) nêu điều kiện và giới hạn của từng lượt.

### Khi chuyển mã nguồn sang máy khác

- Bộ thư viện đã khóa cho Windows x64 với CPython 3.12 x64 có pip. Cần trình biên dịch C++20 như MSYS2 UCRT64 tại `C:\msys64\ucrt64\bin` hoặc MSVC trong Developer Prompt. Máy thử đã có Python và g++. Xem [môi trường](docs/ENVIRONMENT_REPORT.md).
- Khi thiếu bộ đệm, cùng lệnh trên tải các wheel từ PyPI và kiểm SHA-256. Trình khởi động thử tải bộ điểm mốc của Google nếu tệp chưa có. Nếu thiếu mô hình đọc lời, vào **Kho mô hình** để **Tải mô hình** hoặc **Nhập tệp**, sau đó **Kiểm tra và nạp thử** và **Sử dụng**. Không cần lệnh cài đặt thứ hai.
- [requirements.txt](requirements.txt) khóa 35 gói. Giữ `.work/wheels/` nếu muốn dựng lại thư viện ngoại tuyến, `.work/lib-*/` để sử dụng thư viện đã chuẩn bị và `models/` để nhận diện. Dự trù ít nhất 4 GiB trống khi chuẩn bị lần đầu. Các tệp lớn này nằm ngoài Git. Trong lúc chạy cục bộ, giao diện không cần dịch vụ nhận diện qua mạng.

![Quản lý mô hình và kiểm tra trọng số cục bộ](docs/images/models.png)

## Dữ liệu và xử lý lỗi

- Không tự ghi hình, nhận diện danh tính hoặc lưu lịch sử. Chỉ dùng với người đã đồng ý hoặc nội dung bạn có quyền xử lý. Dữ liệu phiên tạm nằm trong RAM. Cấu hình đã lưu ở `.runtime/settings.json`. Lịch sử mặc định ở `.runtime/data/lipvision.sqlite3`. Bản lưu không được ứng dụng mã hóa.
- **Lịch sử → Xóa phiên** hoặc **Xóa tất cả** chỉ xóa bản trong thư mục dữ liệu hiện tại. Tệp đã xuất và nội dung đã sao chép ra clipboard do bạn quản lý.
- Nếu thiếu tài nguyên, mở **Chẩn đoán** rồi **Kho mô hình**. Khi thiếu trọng số VSR, có thể tiếp tục đo chuyển động. Khi thiếu cả bộ điểm mốc, có thể xem video và soạn phụ đề thủ công. Nếu báo sai SHA-256, hãy nhập lại đúng bộ tệp đã đăng ký.
- Nếu máy chạy chậm, chọn **Tiết kiệm**, CPU và CTC. Nếu RAM còn ít, đóng ứng dụng nặng khác. Với lỗi mở camera, kiểm tra lựa chọn thiết bị, quyền camera trong Windows và ứng dụng khác đang dùng thiết bị.

## Hồ sơ kỹ thuật

| Nội dung | Tài liệu |
|---|---|
| Tiến độ | [Kế hoạch](docs/PROJECT_PLAN.md) · [Trạng thái triển khai](docs/IMPLEMENTATION_STATUS.md) · [Nhật ký](docs/CHANGELOG.md) |
| Thiết kế | [Kiến trúc](docs/ARCHITECTURE.md) · [Môi trường](docs/ENVIRONMENT_REPORT.md) · [Quyết định công nghệ](docs/TECHNOLOGY_DECISIONS.md) |
| Nhận diện | [Đánh giá mô hình](docs/MODEL_EVALUATION.md) · [Thêm mô hình](docs/MODEL_ADAPTERS.md) · [Nguồn và giấy phép](THIRD_PARTY_NOTICES.md) |
| Kiểm chứng | [Kiểm thử](docs/TEST_REPORT.md) · [Số đo](docs/BENCHMARK_REPORT.md) · [Dữ liệu JSON](benchmarks/results.json) · [Giới hạn](docs/KNOWN_LIMITATIONS.md) |

Các ảnh trên là ảnh dựng từ thành phần giao diện Qt ngoài màn hình. Lần bàn giao này chỉ kiểm thử nội bộ, không khởi động phiên desktop của người dùng và không mở camera vật lý.
