# Kiến trúc

LIPVISION là chương trình desktop Qt chạy cục bộ. Trình khởi động chọn Python, thư viện và lõi C++ phù hợp. Phiên giao diện không mở camera, micro hoặc nạp trọng số VSR khi khởi động.

```text
Qt / Python (tiến trình chính)
   │ thao tác, tạm dừng, hủy, tua, tốc độ          ↑ sự kiện JSON / khung mới nhất
   ▼                                               │
Tiến trình con theo phiên (spawn)                   │
   ├─ OpenCV MSMF hoặc PyAV → hàng đợi C++ ─┐      │
   ├─ phát lại video bằng PTS ──────────────┤      │
   │   MediaPipe → mốc → C++ đo, căn, cắt ──┴──────┤
   │                      ↓                        │
   └─ phân đoạn 25 Hz → C++ chuẩn hóa              │
        ├─ VI → PyTorch → CTC hoặc CTC + decoder ──┤
        └─ EN → ONNX Runtime → CTC ────────────────┘
```

## Hợp đồng biên

- `cpp/include/lipvision.h` định nghĩa ABI C phiên bản 1. Python dùng `ctypes.CDLL`, giữ mảng NumPy liên tục cho đến khi hàm trả về. C++ không giữ con trỏ vào ảnh Python. Chỉ các trạng thái hàng đợi và đo chuyển động sống qua nhiều lần gọi.
- `FrameQueue` có ba ô RGB cấp phát sẵn và một bộ đệm đọc dùng lại. Khung trả về là một view hợp lệ đến lần đọc kế. Ảnh khẩu hình 88×88 cấp phát riêng để được giữ qua nhiều khung. Producer camera thay khung cũ nhất khi đầy, video phân tích chờ có chỗ. Đóng hàng đợi đánh thức luồng đang chờ và vẫn cho đọc phần còn lại.
- `transport.Latest` dùng một vùng nhớ chung có khóa thử, chứa một ảnh xem trước, một ảnh môi và JSON giới hạn kích thước. Vẽ chậm chỉ làm mất lần xem trước. Số lần bỏ hình ở hàng đợi camera được đếm riêng. Phụ đề đi qua hàng đợi sự kiện dùng chung có 16 ô riêng, có chặn khi người nhận chưa đọc.
- Lệnh hủy và dừng dùng cờ chia sẻ. Dừng camera có thể chờ xử lý nốt đoạn cuối. Hủy tệp ưu tiên giải phóng ngay. Bộ đếm thời gian Qt thăm dò, tiến trình treo quá hạn được kết thúc. Đóng cửa sổ chờ có giới hạn. Khi camera hoạt động, trạng thái hiển thị cả khi đổi trang.
- Mỗi tiến trình xử lý theo dõi tín hiệu kết thúc của tiến trình cha. Nếu giao diện biến mất đột ngột, luồng giám sát đặt cờ hủy, cho phép thu hồi nguồn rồi yêu cầu thoát sau một giây nếu vẫn còn chạy. Khi dừng bình thường, giao diện chủ động đóng tiến trình con trước.
- Không gửi ảnh ra mạng. Luồng nạp mô hình và tải tài nguyên có đường dẫn riêng. Nhập tệp cục bộ chỉ đối chiếu danh mục tin cậy. Các giá trị trong manifest không được thực thi bằng Python.

## Luồng hình ảnh

PyAV ép demuxer theo đuôi, từ chối tham chiếu ngoài và giải mã riêng luồng video. Mốc thời gian theo PTS tương đối, bù bằng tốc độ danh nghĩa nếu không có PTS. Phát lại có thể tua tới keyframe trước rồi giải mã tới vị trí yêu cầu. Phân tích tệp lấy mẫu tối đa khoảng 25 Hz và không phụ thuộc tốc độ phát. Camera dùng đồng hồ đơn điệu. Kích thước xử lý giảm theo cấu hình, tối đa cạnh dài 1280 px.

Face Landmarker ở chế độ VIDEO trả về tối đa hai mặt. Chỉ chuyển sang nhận diện khi thấy đúng một mặt. Bộ lọc dùng lịch sử bảy mẫu để ổn định tọa độ mắt, mũi và miệng nhưng giữ dịch chuyển hiện tại. C++ tìm phép đồng dạng bình phương nhỏ nhất so với mặt chuẩn, lấy mẫu song tuyến tính trực tiếp vào vùng xám 88×88. Tránh xoay toàn bộ khung 256×256. Đây là biến thể nhân quả của phương pháp tham khảo, có thể cho đầu ra khác quy trình gốc.

## Phép đo

| Tín hiệu | Diễn giải |
|---|---|
| Độ mở, chiều rộng | Khoảng cách Euclid giữa mốc 13–14 và 61–291 trên ảnh xử lý, đơn vị pixel |
| MAR | Độ mở chia chiều rộng môi. Đây là quy ước hai cặp mốc của dự án |
| Vận tốc, gia tốc | Sai phân bậc một và hai của MAR theo thời gian thực của nguồn. Bỏ giá trị khi chưa đủ mẫu hoặc có khoảng trống lớn |
| Độ rung mốc | RMS thay đổi của mũi và tâm môi sau chuẩn hóa trục hai mắt, phần trăm khoảng cách hai mắt. Càng thấp càng ổn định |
| Tư thế | Roll từ trục mắt. Yaw và pitch từ ma trận tư thế ước lượng của MediaPipe. Không phải phép đo 3D đã hiệu chuẩn |
| Chất lượng | Quy tắc dựa trên vùng cắt hợp lệ, độ sáng, độ nét, góc đầu và kích thước. Không phải xác suất |
| Chuyển động | Biên độ MAR trong 320 ms hoặc thay đổi đồng thời MAR và chiều rộng môi chia khoảng cách hai mắt. Giữ được hình môi hẹp thoáng qua khi kích thước mặt ổn định |

Các số đo hình học phụ thuộc các mốc do mô hình ước lượng. Không có kích thước vật lý theo mm. Khác biệt về tư thế, ánh sáng hoặc máy ảnh có thể ảnh hưởng đến so sánh.

## Chuỗi và giải mã

`Segmenter` lấy mẫu theo PTS gần nhất ở bước 40 ms. Khi bật **Câu ngắn**, bộ đệm giữ khoảng 440 ms trước chuyển động. Ngưỡng tối thiểu là 6 ảnh hợp lệ trong khoảng trải dài ít nhất 280 ms. Khi tắt, giữ khoảng 320 ms và yêu cầu 8 ảnh trong ít nhất 440 ms. Cả hai cần tối thiểu ba ảnh chuyển động, mật độ từ 9 Hz và thay đổi khẩu hình ngay trong đoạn. Khi có số đo, biên độ MAR dưới 0,018 bị loại để tránh đọc lặp sau khi chốt.

Tự chốt sau khoảng 400 ms không còn tín hiệu chuyển động. Chuyển động được đo trên cửa sổ trượt nên có thể thêm trễ. **Chốt câu** tăng một bộ đếm trong bộ nhớ chung. Tiến trình nhận diện đọc yêu cầu ở khung kế tiếp, ưu tiên đoạn vừa tự kết thúc nếu có và chỉ gửi một lần. Nút không mở thiết bị hay bỏ qua kiểm tra chất lượng. Sau khi chốt thủ công hoặc ngay trước ảnh đầu tiên khi tiếp tục, đặt lại cửa sổ chuyển động để tránh lẫn sang câu sau. Chỉ ảnh qua kiểm tra chất lượng mới đóng góp vào cửa sổ này. Các mốc căn mặt vẫn được giữ.

Cửa sổ liên tục dài xấp xỉ 5 giây với camera, 8 giây với tệp. Gần cuối tệp có thể thêm khoảng 1,5 giây để tránh tách đuôi ngắn. Đứt mốc trên 160 ms, nhảy vị trí hoặc kích thước mặt rõ rệt hay nhiều mặt sẽ ngắt đoạn. Với đoạn tối đa 2,8 giây, tùy chọn câu ngắn có thể bỏ các hình đứng yên liên tiếp ở hai biên. Giữ phần mở đầu khi môi đang mở và xét thay đổi tích lũy trong 320 ms để tránh cắt mất đoạn môi khép chậm. Lấy lại mẫu không thể khôi phục hình đã mất.

Luồng suy luận có tối đa hai đoạn chờ. Video chờ xử lý, camera báo số đoạn vượt tải. Chỉ nạp mô hình đang chọn. Với tệp, nạp sau chuyển động hợp lệ đầu tiên. Với camera, nạp trước khi mở thiết bị để hạn chế mất hình đầu phiên. Khi gặp lỗi mô hình, thông báo cho người dùng và giữ theo dõi hình nếu có thể. CTC thông thường co các token liền nhau trước khi bỏ blank và EOS, ghép theo dấu biên từ SentencePiece. Điểm là trung bình log xác suất ở khung đầu mỗi token phát ra. Mốc thời gian bao phủ cả đoạn.

Với **Câu ngắn** và CTC, đoạn 8–40 bước được chuyển đến [short_ctc.py](../python/lipvision/short_ctc.py). Giữ trạng thái kết thúc ở blank và token riêng biệt, sau đó cộng xác suất mọi đường CTC cho từng ứng viên. VietLip dùng tối đa 12 ứng viên và thêm phương án trống nếu cần. Nếu phương án trống dẫn đầu với xác suất chuỗi CTC từ 0,1 thì dừng và để trống. Nếu chuỗi dẫn đầu đạt ít nhất 1/3, chỉ giữ các chuỗi có xác suất ít nhất bằng một nửa chuỗi đầu. Transformer chấm chính các token này đến EOS trên cùng đặc trưng ảnh. Điểm `ctc_context_score` bằng tổng hai điểm log chia cho hai lần căn bậc hai của số token kể cả EOS. Auto-AVSR thử thêm tối đa ba nhịp lấy mẫu nếu xác suất chuỗi đầu dưới 0,70. Điểm `ctc_sequence_logp` là log của xác suất chuỗi trung bình trên các nhịp, gộp các cách tách token cho cùng một văn bản.

Khi phương án trống đứng đầu bảng xếp hạng cuối cùng, ứng dụng không tạo phụ đề. Nếu có chữ, giữ tối đa hai phương án khác cách điểm đầu không quá 1,25 với Việt hoặc 2,3 với Anh. Các ngưỡng này là lựa chọn kỹ thuật. Xem [đánh giá riêng](SHORT_PHRASES.md).

**Cần xem lại** xuất hiện khi còn cách đọc khác, hoặc điểm câu ngắn dưới −1,5 với VietLip hoặc dưới log tự nhiên của 0,1 với Auto-AVSR. Dòng đã chỉnh có nhãn **Đã sửa**. Đây là gợi ý rà soát, không quy đổi thành xác suất đúng. **Đổi cách đọc…** chỉ cho sửa câu mới nhất khi camera đang hoạt động. Sau kết quả trống, lỗi hay đổi phiên, giao diện bỏ danh sách gợi ý cũ. Mốc và lời gốc vẫn truy xuất được trong trình sửa.

VietLip dùng stem Conv3D có chồng 2 khung mỗi bên, ResNet xử lý theo khối 20 hình và 12 lớp Conformer. Trọng số FP32 được ánh xạ từ tệp đã xác minh. Chế độ giải mã kết hợp do người dùng chọn riêng vẫn dùng Transformer 6 lớp có bộ đệm khóa và giá trị, giữ 3 nhánh. Mỗi bước xét tối đa 6 ứng viên token do decoder đề xuất cùng EOS, xếp hạng bằng log điểm decoder trọng số 0,9 và CTC 0,1. Điểm cuối chia số token kể cả EOS. Các thang điểm chưa được hiệu chuẩn thành phần trăm và không so sánh trực tiếp với nhau.

Khi xem trước, thời gian phát theo PTS và tốc độ người dùng chọn. Bước xem có thể bỏ hình nếu trễ. Tua đặt lại bộ theo dõi và các đồ thị. Phân tích luôn đi từ đầu trên tiến trình mới, độc lập với tốc độ xem. Hủy đặt cờ và bỏ phần chưa xử lý. Tắt camera bình thường cho tối đa 15 giây hoàn tất các đoạn cuối. Ngắt ngay có thể mất đoạn đang giải mã. Khi tiến trình kết thúc, giao diện giải phóng tài nguyên IPC của phiên.

## Dữ liệu

Cấu hình JSON ghi nguyên tử khi lưu hoặc đổi lựa chọn nhanh. Phụ đề ở RAM cho đến khi chủ động xuất hoặc lưu ảnh chụp nội dung vào SQLite. Mọi bản chỉnh sửa giữ văn bản gốc, thời gian gốc, mô hình, ngôn ngữ và điểm. Trường `alternatives` đi cùng bản gốc trong JSON và lịch sử. Các bản cũ không có trường này mặc định dùng danh sách rỗng. Không lưu đường dẫn video trong lịch sử. Xóa lịch sử không xóa bản xuất do người dùng quản lý.

Khi bắt đầu nhận diện, giữ bản phụ đề trước trong trình sửa cho đến khi nhận dòng hợp lệ đầu tiên. Việc này bảo vệ bản nháp nếu thiết bị lỗi hoặc không có khuôn mặt. Giao diện báo trước nếu bản cũ chưa lưu. Phụ đề trực tiếp hiển thị trên hình tối đa năm giây và còn trong dòng thời gian. Tạm dừng đọc xóa chữ trên hình, vẫn duy trì xem camera. Bản chụp JSON và từng phiên lịch sử được kiểm tra cả lúc lưu và mở, giới hạn 20.000 đoạn và 16 MiB mỗi bản.
