# Tích hợp một mô hình nhận diện

LIPVISION tách khai báo tệp, suy luận và hiển thị. Để đổi giữa hai mô hình đã tích hợp, vào **Kho mô hình**, chọn một mục, bấm **Kiểm tra và nạp thử** rồi **Sử dụng**. Không cần viết mã cho thao tác này.

## Quản lý tệp

- [registry.py](../python/lipvision/registry.py) tìm tệp JSON trong [models/manifests](../models/manifests/). Tên tệp trùng mã mô hình. Mỗi mục có ngôn ngữ, nguồn HTTPS, điều kiện sử dụng, số token và danh sách tệp theo thứ tự.
- Dữ liệu đặt dưới `models/<id>/`. Riêng bộ điểm mốc đặt ở `models/face_landmarker.task`. Giao diện nhận đúng tệp mô hình chính và tìm các tệp đi kèm cùng thư mục. Không nhập thư mục phần mềm, file nén hoặc mã Python qua giao diện.
- Các mã `motion`, `face` và `manifests` được dành riêng. Hai mã có sẵn gắn với nguồn tải cố định. Không sửa tên một mô hình đã có để gắn ngôn ngữ khác.
- Nút tải chỉ hoạt động với nguồn đã định trong mã. Không tự động truy cập URL ghi trong một manifest bổ sung. Tệp mới được đọc theo khối, kiểm tra giới hạn, kích thước và SHA-256 trước khi thay thế tệp đích. Một manifest chỉ nên được thêm bởi người bảo trì sau khi xem xét nguồn. Mã băm xác minh nội dung khớp với bản đã chọn, không chứng nhận nhà phát hành an toàn.

## Mô hình mới cùng hợp đồng Auto-AVSR

1. Xác nhận quyền sử dụng, ngôn ngữ, tần số ảnh, quy ước căn mặt, chuẩn hóa, tokenizer và khả năng chạy hoàn toàn từ hình ảnh. Không dùng graph bắt buộc phải có audio. Kiểm tra graph tự chứa tensor, không dùng custom op ngoài hay tệp trọng số tham chiếu tới vị trí khác.
2. Lấy [manifest tiếng Anh](../models/manifests/auto-avsr-en.json) làm mẫu. Đặt mã duy nhất gồm 2–48 ký tự ASCII chữ thường, số và gạch ngang, bắt đầu bằng chữ hoặc số. Đổi tên hiển thị, nguồn, license, mã ngôn ngữ 2–3 chữ thường và số nhãn. Giữ `adapter` là `auto_avsr_ctc_v1`.
3. Đặt phần tử thứ nhất của `files` là tên tệp ONNX, thứ hai là `tokens.json`. Mỗi bản ghi có `name`, `size` tính bằng byte, `sha256` 64 ký tự hex thường của đúng tệp nhị phân. Trên Windows dùng thuộc tính `Length` của `Get-Item` và `Get-FileHash -Algorithm SHA256` để kiểm tra. Đối chiếu thêm với nguồn phát hành.
4. Graph nhận một đầu vào `video` FP32 `[1,1,T,88,88]`, T động, 25 Hz, ảnh xám chuẩn hóa như [mô tả](MODEL_EVALUATION.md). Đầu ra duy nhất `log_probs` FP32 `[T,V]` hữu hạn. Dữ liệu token là mảng JSON đúng V chuỗi in được, đầu tiên `<blank>`, cuối cùng `<eos>`. Kiểm tra quy ước biên từ ▁.
5. Kiểm tra lại danh mục ở phiên mới, nhập tệp cục bộ và nạp thử. Xác nhận bằng video hợp pháp chưa dùng làm tham chiếu đầu vào. Đo cả đoạn ngắn, đoạn gần 10 giây, trường hợp không có mặt và lỗi CPU/GPU. Cập nhật bảng ngôn ngữ trong [settings.py](../python/lipvision/settings.py) nếu muốn hiển thị tên dịch.

## Kiến trúc khác

[recognition.Adapter](../python/lipvision/recognition.py) là giao diện kiểu Protocol. `adapter_for` là nơi chọn bộ chuyển đổi. [VietLip](../python/lipvision/so17.py) là ví dụ có decoder riêng. Một họ có trọng số, tokenizer hay quy ước blank khác cần adapter riêng và kiểm tra manifest tương ứng.

| Thành phần | Trách nhiệm |
|---|---|
| `model`, `available()` | Trả metadata và danh sách runtime thật sự có thể thử, tránh nạp trọng số chỉ để dựng danh mục |
| `load()` | Kiểm mã băm, từ vựng, hình dạng và loại tensor trước khi dùng. Cho phép gọi lại an toàn. Báo `ModelError` rõ nguyên nhân |
| `preprocess()` | Chuyển chuỗi ảnh đã căn chỉnh sang đúng tensor của mô hình |
| `decode()` | Trả chuỗi và điểm gốc nếu có. Chuỗi rỗng là kết quả hợp lệ |
| `recognize()` | Chạy theo chuỗi, trả `Decoded` với điểm hoặc `None`, loại điểm, thời gian đo thực tế, backend và tối đa hai phương án khác |
| `short_phrases` | Cờ do `adapter_for()` chuyển vào khi tạo adapter. Phải cho phép tắt tối ưu câu ngắn. Chỉ dùng cách xếp lại phù hợp với bộ token và các đầu ra mô hình thực sự cung cấp |
| `backend`, `notice` | Cập nhật thiết bị thực dùng và thông báo khi phải chạy lại bằng CPU |
| `release()` | Bỏ tham chiếu đến session, tensor và tokenizer, kể cả khi nạp dở hoặc có lỗi |

Các mô hình đang hỗ trợ cùng dùng vùng xám 88×88. Mô hình đòi hỏi ảnh màu, crop khác, chiều thời gian khác hoặc số bước đầu ra khác cần điều chỉnh rõ ràng ở [tracking](../python/lipvision/tracking.py), [sequence](../python/lipvision/sequence.py), [lõi ảnh](../cpp/src/vision.cpp) và hợp đồng IPC nếu ảnh xem trước thay đổi. Không ép kích thước tùy ý.

Với checkpoint PyTorch, không bỏ giới hạn SHA hay mở quyền unpickle chỉ để thử một tệp. Ưu tiên định dạng dữ liệu thuần và mô hình có nguồn được kiểm chứng. Bổ sung kiểm thử tải đúng/sai, mất tệp, không mạng, giải mã, rò bộ nhớ và phục hồi. Cập nhật tài liệu về nguồn, giới hạn giấy phép và kết quả đo trước khi bật nhãn hỗ trợ trong sản phẩm.
