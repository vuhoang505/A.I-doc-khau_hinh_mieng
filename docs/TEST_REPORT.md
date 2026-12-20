# Báo cáo kiểm thử

Ngày 19/12/2026 trên [máy Windows x64 đã khảo sát](ENVIRONMENT_REPORT.md). Kết quả bộ `unittest` cuối với tùy chọn `--rebuild --render` là **140 đạt, 0 lỗi, 0 thất bại, 0 bỏ qua**, thời gian chạy bài kiểm thử 257,743 giây. Tiến trình điều phối ghi nhận 263,6 giây từ lúc tạo tiến trình đến khi thu kết quả, mã thoát 0.

Không gọi lệnh khởi động ứng dụng, không hiển thị cửa sổ, không mở camera vật lý và không tạo ứng dụng .exe. Bộ kiểm thử giao diện dùng plugin Qt ngoài màn hình, không gọi `desktop()`, `Window.show()` hoặc `app.exec()`. Tệp tạm của từng bài thuộc thư mục con riêng ở `.work/`.

## Phạm vi đã chạy

| Mô-đun | Đạt | Phép kiểm tra tiêu biểu |
|---|---:|---|
| [test_bootstrap.py](../tests/test_bootstrap.py) | 5 | Cờ trình thông dịch cô lập, đối chiếu 35 wheel và quan hệ phụ thuộc, xử lý cache thiếu hoặc hỏng, loại đường dẫn thoát thư mục và tệp lệnh. Dựng lại môi trường từ wheel cục bộ, biên dịch lại C++20 thành DLL tạm và nạp ABI 1 trong Python con |
| [test_native.py](../tests/test_native.py) | 12 | ABI, thông tin CPU, giới hạn bộ đệm, đánh thức khi đóng, bỏ cũ khi đầy, luồng sản xuất và tiêu thụ 2.500 khung đúng thứ tự. Phép thử riêng với 2.500 khung 640×360 sau làm nóng có chênh RSS dưới 16 MiB. Kiểm tra tọa độ ngoại lệ, phép quay, đạo hàm, vùng cắt, chuẩn hóa so với NumPy |
| [test_media.py](../tests/test_media.py) | 26 | Mô phỏng thiết bị vắng, ngắt kết nối và thu hồi. Tệp rỗng, hỏng, sai định dạng, WebM có tiếng chỉ giải mã hình, MP4 im lặng, PTS, tua, lấy mẫu. Mốc mặt thật, hai mặt trong ảnh ghép, che môi, tối, nhòe, lệch góc, mất mốc và phân đoạn. Kiểm tra môi thu hẹp, khép chậm ở 25 và 60 FPS, ngắt câu, khoảng nghỉ, không phát hiện nhầm sau hình che môi |
| [test_models.py](../tests/test_models.py) | 20 | Danh mục và ngoại tuyến, từ chối tráo ngôn ngữ hay mã băm tích hợp, tệp không tin cậy, import hỏng hoặc hủy, chuyển hướng HTTPS, thiếu mạng, vocabulary, CTC, tìm kiếm theo tiền tố và bộ đệm decoder. Thử tình huống không GPU, lỗi khởi tạo, lỗi chạy GPU rồi dùng lại đúng dữ liệu trên CPU |
| [test_short.py](../tests/test_short.py) | 14 | Xác suất mọi đường CTC trên ví dụ nhỏ, token lặp, lựa chọn trống, thay đổi nhịp, kiểm tra điểm Transformer đến EOS và giữ bằng chứng hình ảnh mạnh. Thử lại bằng CPU khi GPU lỗi giữa chừng. Suy luận trên hai ngôn ngữ bằng ảnh thật, với chốt tay và tự ngắt trên nhánh trực tiếp |
| [test_worker.py](../tests/test_worker.py) | 21 | Kênh ảnh và sự kiện, khóa bị giữ, hủy sớm, lỗi bộ mốc, nạp trước nguồn trực tiếp, tách chuyển động khi chốt và tiếp tục, ký tự lỗi không làm hỏng đoạn sau, tua khi tạm dừng, phát lại, hủy phân tích. Nạp ONNX thật, nhận diện Việt trên video im lặng, không nạp VSR khi vắng mặt. Dừng đột ngột tiến trình con và thử tác vụ mới, dừng tiến trình cha thử nghiệm và xác nhận tiến trình video tạm dừng tự thoát |
| [test_data.py](../tests/test_data.py) | 20 | Cấu hình, đường dẫn, phân tích thời gian, WER/CER, bản gốc, cách đọc khác và chỉnh sửa, TXT/SRT/VTT/JSON, ký tự đặc biệt, JSON sai kiểu hoặc quá lớn, ghi tệp thất bại, lưu và xóa SQLite, phát hiện nội dung và metadata hỏng |
| [test_ui.py](../tests/test_ui.py) | 22 | 10 trang, hai chế độ màu, kích thước 1290×800 và 876×675, đổi ngôn ngữ và mô hình khi xem trước. Chốt câu, gợi ý, hoàn tác khi camera đang hoạt động với nguồn thử, cảnh báo khi điểm yếu, loại gợi ý cũ khi lỗi hoặc kết quả trống. Tải tài nguyên có hủy, chẩn đoán, chỉnh sửa, lịch sử, 500 đoạn trên timeline. Tệp thật qua xem trước, tua, đổi tốc độ, phân tích, phụ đề, quay về đoạn đã chọn. Hủy và đóng an toàn, bảo vệ nháp khi video lỗi hoặc không có kết quả. Phát tệp theo PTS qua luồng trực tiếp, kiểm tra chữ, tạm dừng, tiếp tục và giải phóng hình |
| **Tổng** | **140** | Không có bài bị bỏ qua trong lượt ghi nhận |

Phép thử dùng đối tượng thay thế để đặt lỗi thiết bị, mạng, GPU và hộp thoại. Dữ liệu điểm mốc dựng cho kiểm thử hình học chỉ đi qua phép tính tương ứng. Các phép kiểm tra tạo văn bản từ video, độ trễ và WER/CER dùng mô hình và video thật. Chỉ thay nguồn khung hình trong bài trực tiếp và chặn `cv2.VideoCapture` trong tiến trình thử. Chưa kiểm tra thiết bị thật, micro hay quyền truy cập camera từ cửa sổ Windows.

## Kiểm chứng ngoài bộ unittest

- Đối chiếu ngoại tuyến 35 wheel, sáu tệp mô hình, chín video và nhãn đi kèm. Kiểm tra SHA-256, mốc cắt và nhãn của 126 mẫu cho [bài thử câu ngắn](SHORT_PHRASES.md), trong đó một tệp cũng có trong lượt VLR sáu video. Đối chiếu [tổng theo nhóm](../benchmarks/short_results.json) và [tám lượt đo lại](../benchmarks/short_regression.json). Đã phân tích cú pháp 47 tệp Python và kiểm tra 125 liên kết nội bộ trong 14 tài liệu. Kiểm tra liên kết cục bộ không xác nhận khả năng truy cập mọi liên kết Internet.
- Đã đọc metadata và nạp thành công plugin Windows `qwindows.dll` của Qt 6.10.2 bằng `QPluginLoader` trong tiến trình cô lập. Xác nhận không có đối tượng `QCoreApplication` trước và sau phép thử này. Chưa mở nền tảng đồ họa trên màn hình thật.
- Đã tải các tài nguyên vào máy và kiểm toàn tệp bằng SHA-256. Kiểm tra lại sáu địa chỉ qua HTTP Range 0–63 dùng HTTPS với quy tắc chuyển hướng của kho. Cả sáu trả mã 206, tổng kích thước và 64 byte đầu khớp tệp cục bộ. Đây là kiểm tra lại đường tải tại thời điểm thử. Bước nạp mô hình vẫn xác minh đầy đủ.
- Đã thử các adapter Python với trọng số thật, video im lặng và luồng hình WebM. Đo CTC và decoder kết hợp cho Việt. Đo tiếng Anh trên CPU, DirectML 0 + CPU và DirectML 1 + CPU. Điểm số được tính sau khi suy luận. Xem [báo cáo benchmark](BENCHMARK_REPORT.md) và [dữ liệu tổng hợp](../benchmarks/results.json).
- Dựng 20 ảnh trang với hai kích thước và hai chế độ màu tương ứng, thêm một ảnh kiểm tra vị trí chọn cách đọc trên màn hình nhỏ và bốn ảnh kiểm tra giao diện khi xử lý video trong bộ nhớ đệm. Chỉ giữ [tổng quan](images/overview.png) và [kho mô hình](images/models.png) không chứa người trong hồ sơ bàn giao.
- Đo riêng chu kỳ định giờ Qt trong lúc phân tích và dựng lại hình ngoài màn hình. Số đo không bao gồm trình quản lý cửa sổ của Windows.
- Một số thông báo chẩn đoán của MediaPipe/TFLite báo tắt cơ chế feedback tensors theo signature. Các lượt ghi nhận vẫn trả về mốc và kết quả, không bỏ qua lỗi kiểm thử.

## Lỗi đã gặp và khắc phục

- Trình nạp công cụ và đường dẫn dự án có khoảng trắng, dấu tiếng Việt. Đã tách môi trường cục bộ, gọi trình biên dịch bằng danh sách đối số với tên tệp tương đối và kiểm tra bằng cách nạp DLL.
- Kênh Pipe của Windows bị từ chối trong môi trường thử hạn chế. Thay bằng vùng nhớ chung hữu hạn. Bài thử tiến trình cha dừng đột ngột cũng chuyển sang thông báo PID bằng bộ nhớ chung. Lượt tổng hợp không cần Pipe giữa các thành phần ứng dụng.
- Tải mô hình khi đang thu làm bỏ hình đầu phiên. Đã chuyển bước chuẩn bị tới sau khi người dùng bấm bật và trước khi mở nguồn. Nhánh tệp vẫn đợi chuyển động.
- Ngăn chốt hai lần do dấu chuyển động từ câu trước, bỏ qua điểm mốc ảnh không hợp lệ khi xét chuyển động và bảo vệ đoạn khép môi từ từ. Thử nghiệm [câu ngắn](SHORT_PHRASES.md) phân biệt trường hợp hiện sai chữ và bỏ trống.
- Tránh mất nháp khi không tạo được chữ. Kiểm tra tính hợp lệ của dữ liệu trước khi thay bản hiện tại, bảo vệ khi hủy, phân biệt lưu toàn bộ dữ liệu với xuất định dạng chỉ giữ lời.
- Khi không có dữ liệu GPU, xóa giá trị cũ. Tự giải phóng cửa sổ con sau khi chỉnh sửa và xóa hình camera khi dừng, kể cả khi xử lý bị lỗi.

## Tái lập dành cho phát triển

Đây là lệnh kiểm thử độc lập. [Lệnh khởi động duy nhất cho người dùng](../README.md) không chạy các phép kiểm này. Dùng CPython 3.12 x64 trong thư mục dự án. Tập lệnh phát triển dùng môi trường cục bộ, có thể chuẩn bị thư viện còn thiếu khi máy có mạng. Kiểm tra có đủ ba bộ tài nguyên MediaPipe, VietLip và Auto-AVSR cùng các mẫu thử video và câu ngắn trước khi so sánh số bài.

```powershell
python -I -S -B -X utf8 scripts/check.py --rebuild --render
```

Tùy chọn `--rebuild` cần thêm dung lượng tạm cho một bản thư viện mới. Tùy chọn `--render` ghi ảnh thử có thể chứa khung hình mẫu vào `.work/`. Bỏ tùy chọn này nếu không muốn ghi ảnh. Khi thiếu tệp mẫu, trọng số hoặc không yêu cầu dựng lại, một số bài sẽ ghi rõ lý do bỏ qua. Kiểm tra dòng tổng hợp thay vì chỉ dựa vào mã thoát.

Nếu cần lấy lại các mẫu đánh giá đã công bố và có quyền sử dụng, [scripts/samples.py](../scripts/samples.py) hỗ trợ bước riêng dưới đây. Dùng khoảng 34 MB khi chưa có tệp. Có mẫu yêu cầu máy chủ hỗ trợ HTTP Range. Tệp không đúng SHA-256 sẽ bị từ chối. [Nguồn và giấy phép](../THIRD_PARTY_NOTICES.md).

```powershell
python -I -S -B -X utf8 scripts/samples.py --download
```

[Bộ đo câu ngắn](SHORT_PHRASES.md) dùng 126 mẫu riêng, một trong số đó đã dùng ở lượt VLR sáu video. Trình khởi động không tải các mẫu này. Chỉ chạy dòng tải mẫu khi bạn có quyền sử dụng dữ liệu cho nghiên cứu. Các dòng còn lại đọc tệp ngoại tuyến từ bộ đệm. Đối chiếu từng cặp trên cùng hình, điểm mốc và mốc thời gian.

```powershell
python -I -S -B -X utf8 scripts/short_samples.py --download
python -I -S -B -X utf8 scripts/evaluate_short.py --language vi
python -I -S -B -X utf8 scripts/evaluate_short.py --language vi --rest
python -I -S -B -X utf8 scripts/evaluate_short.py --language vi --rest --native-rate
python -I -S -B -X utf8 scripts/evaluate_short.py --language vi --longer
python -I -S -B -X utf8 scripts/evaluate_short.py --language en
python -I -S -B -X utf8 scripts/evaluate_short.py --language en --rest
python -I -S -B -X utf8 scripts/evaluate_short.py --language en --fps 25
```

Chọn từng phép đo độc lập theo nhu cầu. Với tệp PSA, thay `cpu` bằng `gpu` hoặc `gpu1` để kiểm tra DirectML và xem trường `backend` thực tế trong kết quả.

```powershell
python -I -S -B -X utf8 scripts/evaluate_vlr.py --decoder ctc
python -I -S -B -X utf8 scripts/evaluate_vlr.py --decoder beam
python -I -S -B -X utf8 scripts/benchmark.py .work/psa.webm --model auto-avsr-en --backend cpu
python -I -S -B -X utf8 scripts/benchmark.py .work/psa-en.webm --model auto-avsr-en --reference .work/psa-en.txt
python -I -S -B -X utf8 scripts/benchmark.py .work/address.webm --model auto-avsr-en --reference .work/address.txt
python -I -S -B -X utf8 scripts/stream_probe.py --language vi
python -I -S -B -X utf8 scripts/stream_probe.py --language en
python -I -S -B -X utf8 scripts/ui_probe.py --language vi
python -I -S -B -X utf8 scripts/ui_probe.py --language en
```

Báo cáo đo ghi JSON ra đầu ra chuẩn. Tiến độ và thông báo thư viện có thể đi qua luồng lỗi chuẩn. Mặc định không in bản lời nhận diện. [Giới hạn đã biết](KNOWN_LIMITATIONS.md) nêu các bước chưa nghiệm thu.
