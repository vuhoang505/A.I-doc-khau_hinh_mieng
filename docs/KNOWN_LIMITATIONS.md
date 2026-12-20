# Giới hạn đã biết

Phạm vi ghi nhận ngày 19/12/2026. Xem [kết quả kiểm thử](TEST_REPORT.md) và [các phép đo](BENCHMARK_REPORT.md) trước khi suy rộng sang video hoặc phần cứng khác.

## Khả năng đọc khẩu hình

- [Chế độ Câu ngắn](SHORT_PHRASES.md) giúp giữ đoạn ngắn và thử thêm cách đọc. Một số lời chào vẫn bị bỏ sót hoặc chỉ đúng một phần. Cũng có trường hợp “chào các bạn” bị đọc thành lời chào khác. Ngôn ngữ được chọn thủ công trên Camera hoặc Video. Chế độ **Chỉ đo môi** không sinh phụ đề.
- **Chốt câu** kết thúc đoạn hiện có. Nút không bỏ qua kiểm tra mặt, độ rõ, số ảnh hay chuyển động. Bấm quá sớm có thể chia đôi một từ. Thời gian giải mã có thể tăng ở đoạn ngắn và DirectML chưa được đo riêng cho mọi nhịp lấy mẫu. Nhãn **Cần xem lại** cảnh báo câu có nhiều cách đọc hoặc điểm thấp. Câu không có nhãn này vẫn có thể sai. Có thể chọn gợi ý khác hoặc sửa thủ công. Thao tác này không huấn luyện lại mô hình.

- Ứng dụng tạo **phụ đề nháp**. Một chuyển động môi có thể tương ứng nhiều âm vị, từ và thanh điệu tiếng Việt. Chuyển động khi nhai hoặc cười có thể bị hiểu nhầm là nói. Một người nói nhỏ, nói rất ngắn hay ít mở miệng có thể không tạo ra đoạn nào. Không dùng bản đoán làm căn cứ duy nhất để xác nhận phát ngôn.
- VietLip SO17 chỉ đọc tiếng Việt, Auto-AVSR LRS3 chỉ đọc tiếng Anh. Không tách người nói, nhận diện danh tính, phát hiện ngôn ngữ, tự dịch hoặc bảo đảm giữ đúng tên riêng, dấu câu và chính tả. Chọn đúng ngôn ngữ trong **Kho mô hình** hoặc **Cài đặt**.
- Bộ theo dõi báo tối đa hai khuôn mặt và chỉ chuyển sang đọc lời khi thấy đúng một mặt. Có thể bỏ sót mặt nhỏ hoặc mặt bị che. Không thể bảo đảm hai người đứng cùng vị trí ở hai cảnh liên tiếp sẽ được tách câu đúng.
- Tư thế và mốc là ước lượng. Khoảng cách tính trên ảnh đã thu nhỏ, không phải độ dài vật lý. Góc lệch, mặt nhỏ, môi ra khỏi khung, che khẩu hình, chuyển cảnh, ánh sáng yếu, tỷ lệ hình thấp hoặc nén mạnh có thể làm sai kết quả. Quy tắc phát hiện che khuất dựa trên chi tiết hình ảnh, chưa kiểm chứng cho mọi loại vật che.
- Lời xuất hiện khi kết thúc cửa sổ chuyển động. Dữ liệu đầu ra có mốc theo **đoạn**, không có mốc chính xác từng từ hoặc luồng chữ tức thời. Tiếng đều kéo dài có thể bị cắt giữa từ. Lấy lại mẫu 25 Hz không thay thế được hình đã mất. Giải mã 3 nhánh có thể tốn thêm RAM, thời gian và suy ra từ không được nói.
- Điểm CTC và điểm kết hợp chưa được hiệu chuẩn thành xác suất, không nên so sánh trực tiếp giữa mô hình hoặc decoder. Sáu mẫu Việt có nhãn ASR tự động, gồm một trường hợp không phát hiện mặt. Chưa có tập chuẩn độc lập và chưa loại trừ chồng lặp với nguồn huấn luyện. Hai video Anh có tỷ lệ lỗi rất khác nhau. Không có con số chính xác chung cho ứng dụng.

## Máy và thiết bị

- Phiên này không khởi động ứng dụng desktop hoặc bật camera thật theo yêu cầu. Đã kiểm tra riêng các thành phần khởi động, giao diện Qt ngoài màn hình, mô hình, luồng video và phát tệp theo nhịp vào nhánh trực tiếp. Chưa kiểm tra toàn bộ phiên từ Terminal đến cửa sổ Windows thật, hộp thoại hệ thống, nhiều màn hình, thiết lập DPI khác nhau hay thời gian từ thao tác chuột đến hiển thị.
- Windows liệt kê Integrated Camera. Trạng thái đó không xác nhận quyền mở, FPS, độ phân giải thương lượng, chỉ số sau khi cắm lại thiết bị hay khả năng điều khiển driver. Một số driver MSMF có thể bỏ qua thông số yêu cầu. Nếu bị chặn, kiểm tra quyền và đóng phiên đang chiếm thiết bị. Đổi camera bằng nút làm mới khi chưa có tác vụ.
- Các số FPS trực tiếp là tốc độ đọc ảnh trong phép phát lại, không phải kết quả đo webcam. Phép đo RAM ngắn và video dài nhất khoảng 4 phút 9 giây chưa thay cho kiểm thử liên tục nhiều giờ. Bộ đệm ảnh và đoạn chờ có giới hạn, danh sách phụ đề trong phiên vẫn tăng theo số đoạn. Kết thúc và lưu riêng từng phiên dài khi cần.
- Lệnh khởi động và wheel khóa cho Windows x64, CPython 3.12 x64 và trình biên dịch C++20. Đã thử MinGW-w64 UCRT64. Chưa thử bản MSVC, Clang, CMake, Windows ARM, Linux, macOS hay một máy trắng không có Python và compiler. Máy mới cần có công cụ trước, quyền ghi vào thư mục dự án và mạng nếu thiếu bộ đệm.
- Nhận diện Việt chạy PyTorch CPU. DirectML được thử với ONNX tiếng Anh, có thể chuyển một số hoặc toàn bộ phép tính sang CPU. Chỉ số 0 và 1 phụ thuộc thiết bị. NVML nếu khả dụng chỉ đo tổng mức dùng trên GPU NVIDIA đầu tiên. Không gán dữ liệu GPU đó cho riêng mô hình hoặc suy ra tải GPU tích hợp. Nếu thiếu API, giao diện để trống chỉ số tương ứng.

## Video và dữ liệu

- Chỉ đọc tệp cục bộ trong [danh sách định dạng](../python/lipvision/formats.py), chọn luồng video đầu tiên không phải ảnh bìa. Từ chối nguồn ngoài, video hỏng, không có hình và một số độ phân giải bất thường. Có giới hạn cạnh đầu vào 8.192 px và 34 triệu pixel mỗi hình. Phụ thuộc codec sẵn có trong PyAV. Kiểm thử thực tế tập trung vào MP4 và WebM.
- Trên tệp thiếu timestamp hoặc thời lượng, ứng dụng có thể cần ước lượng theo FPS, không thể tua hoặc không hiển thị phần trăm tiến độ. Phát nhanh có thể bỏ hình xem trước. Phân tích tệp xử lý riêng từ đầu. Chỉ một tác vụ nguồn chạy tại một thời điểm.
- Tạm dừng đọc vẫn tiếp tục xem camera và đo chuyển động. Kết quả đang xử lý có thể về sau khi tạm dừng. Tắt camera bình thường có thời gian chờ hữu hạn. Hủy, ngắt ngay hoặc sự cố tiến trình có thể làm mất đoạn chưa trả về. Bản nháp chưa lưu có thể mất khi mất điện hoặc chương trình bị kết thúc cưỡng bức.
- JSON định dạng `lipvision/1` và từng bản lịch sử hỗ trợ 1–20.000 đoạn, tối đa 16 MiB, nội dung mỗi dòng tối đa 8.192 ký tự. Có thể xuất TXT, SRT và VTT, chỉ JSON của ứng dụng mới giữ đầy đủ dữ liệu để mở lại từ tệp. Chỉnh tay có thể tạo đoạn chồng lấn dù giao diện cảnh báo. Dữ liệu gốc do tệp JSON nhập cung cấp không có chữ ký chứng minh nguồn.
- Lịch sử, cấu hình và tệp xuất không được mã hóa bởi ứng dụng. Người có quyền đọc thư mục có thể xem. Xóa lịch sử không xóa các bản sao, clipboard, tệp xuất hoặc bản sao lưu của hệ điều hành. Lựa chọn thư mục đồng bộ có thể khiến phần mềm đồng bộ riêng của người dùng tải tệp lên mạng.
- Tải thư viện và tài nguyên yêu cầu HTTPS tới các nguồn đã khai báo. Máy ngoại tuyến cần đủ thư viện và tệp mô hình. Mã băm phát hiện sai khác với bản đã chọn, không chứng minh an toàn tuyệt đối. Kết thúc đột ngột lúc tải có thể để lại tệp tạm. Chỉ nhập mô hình đã biết nguồn. Chưa thực hiện kiểm toán an toàn độc lập.

## Quyền sử dụng

Chỉ dùng khi có quyền xử lý hình ảnh và sự đồng ý phù hợp. Không có bước huấn luyện, không dùng API trả phí. Điều kiện trọng số VietLip chưa xác nhận quyền phát hành lại, bản Auto-AVSR chọn dùng giới hạn nghiên cứu phi thương mại. Xem [thông tin bên thứ ba](../THIRD_PARTY_NOTICES.md) trước khi sử dụng ngoài môi trường thử nghiệm.
