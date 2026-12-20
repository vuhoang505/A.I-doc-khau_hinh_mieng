# Đánh giá mô hình đọc khẩu hình

Khảo sát ngày 19/12/2026. Máy thử và giới hạn phần cứng ở [báo cáo môi trường](ENVIRONMENT_REPORT.md). Thời gian thực đo, WER và CER ở [báo cáo hiệu năng](BENCHMARK_REPORT.md). Chỉ hai tổ hợp VSR dưới đây đã nạp và tạo văn bản từ hình ảnh trong LIPVISION. Không huấn luyện, dịch lời từ mô hình khác hoặc dựa vào phụ đề có sẵn khi suy luận.

## Hai bộ nhận diện đã kiểm chứng

| Thuộc tính | Tiếng Việt | Tiếng Anh |
|---|---|---|
| Mã | `vietlip-so17`, mặc định | `auto-avsr-en` |
| Nguồn trọng số | [VietLip 1.10.5 SO17](https://github.com/ntthienphuc/Vietlip/releases/tag/vietlip-1.10.5-so17) của ntthienphuc, đối chiếu [metadata phát hành](https://api.github.com/repos/ntthienphuc/Vietlip/releases/tags/vietlip-1.10.5-so17) | [Bản ONNX INT8 của eschmechel](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx), bắt nguồn từ [Auto-AVSR của Ma và cộng sự](https://github.com/mpc001/auto_avsr) |
| Tệp và dung lượng | `SO_seed17.pt` 973.779.255 byte, `vi.model` 29.678, `vi_units.txt` 21.904 | `lipread_ctc.int8.onnx` 203.357.712 byte, `tokens.json` 78.452 |
| Hợp đồng thực thi tại đây | PyTorch CPU FP32, state dict của đúng nhánh SO seed 17, 767 tensor | ONNX Runtime CPU hoặc DirectML kết hợp CPU, graph INT8 động, đầu vào/ra FP32 |
| Ảnh | T ảnh xám vùng môi, 25 Hz, tensor `[1,1,T,88,88]`. Khối ảnh chia 20 hình có chồng biên để giảm RAM | Cùng hình dạng. T động tối đa 500 theo model card. Tên đầu vào duy nhất `video` |
| Đầu ra | Encoder 12 lớp, CTC 2.002 nhãn, có decoder Transformer 6 lớp tùy chọn | `log_probs[T,5049]`. Bản chuyển đổi chỉ có encoder và đầu CTC |
| Từ vựng | SentencePiece 2.000 mảnh. ID mạng bằng ID SentencePiece + 1. Blank 0, EOS 2001 | 5.049 phần tử kể cả blank 0 và EOS 5048. Xử lý ranh giới từ bằng ký hiệu ▁ |
| Giải mã | CTC, thêm xếp hạng bằng Transformer cho câu ngắn. Tùy chọn khác là tìm kiếm 3 nhánh với CTC 0,1 và decoder 0,9 | CTC, có tìm kiếm tiền tố và lấy mẫu lại ở đoạn ngắn. Không có mô hình ngôn ngữ ngoài |
| Nguồn hình | Camera hoặc tệp. Đã kiểm tra bằng tệp MP4 không có luồng tiếng | Camera hoặc tệp. Đã kiểm tra bằng WebM chỉ giải mã luồng hình |
| Mạng | Dùng ngoại tuyến khi đủ thư viện và tệp đã kiểm mã băm | Tương tự |
| Điều kiện | Chưa thấy giấy phép chung rõ ràng cho quyền sao chép lại mã hoặc phát hành lại trọng số. Nguồn có hướng dẫn tải để chạy cục bộ | Mã gốc Apache-2.0. Bên chuyển đổi ghi trọng số kế thừa điều kiện nghiên cứu phi thương mại của LRS3 |

Mỗi mô hình được tải trực tiếp vào kho cục bộ, kiểm tra kích thước và SHA-256. [Manifest tiếng Việt](../models/manifests/vietlip-so17.json) và [manifest tiếng Anh](../models/manifests/auto-avsr-en.json) ghi mã băm của từng tệp. Không đưa trọng số vào Git. Việc tải được một tệp công khai không tự cấp quyền thương mại hay tái phân phối. Xem [thông tin bên thứ ba](../THIRD_PARTY_NOTICES.md).

### VietLip

- Đã đối chiếu [manifest tác giả](https://github.com/ntthienphuc/Vietlip/blob/bd853c7497630b17f1dff8df9e92d9b54124099b/server/models/MODEL_MANIFEST.json), [bộ token](https://github.com/ntthienphuc/Vietlip/tree/bd853c7497630b17f1dff8df9e92d9b54124099b/server/assets/tokenizers) và [cấu hình máy tính](https://github.com/ntthienphuc/Vietlip/blob/bd853c7497630b17f1dff8df9e92d9b54124099b/server/README.md). Hai tệp từ vựng cùng revision. Bản phát hành ghi rõ đầu vào từ hình camera và đầu ra phụ đề Việt.
- Chỉ đọc trọng số đã xác minh. Không dùng trình cài của nguồn, máy chủ, ứng dụng Android hay gợi ý đám mây. LIPVISION hiện thực suy luận bằng các phép toán PyTorch trong [so17.py](../python/lipvision/so17.py) và [beam.py](../python/lipvision/beam.py).
- Từ chối thay SHA của cả ba tệp qua manifest, từ chối checkpoint yêu cầu globals ngoài danh sách an toàn. Chỉ đọc bằng `weights_only=True`, `mmap=True` và `map_location="cpu"`. Kiểm tra nhận dạng checkpoint, kích thước tensor và thứ tự từng token. Không thêm ngoại lệ để nạp pickle tùy ý. Đây là biện pháp giảm rủi ro, xem [hướng dẫn của PyTorch](https://github.com/pytorch/pytorch/security/policy).
- CTC dùng ít bộ nhớ hơn trong phép đo tại đây. Bộ giải mã kết hợp có thể dùng ngữ cảnh nhưng cũng có thể bổ sung từ sai. Chênh lệch trên vài clip không đủ để kết luận bộ nào chính xác hơn.

### Auto-AVSR

- Lấy đúng revision [9359b251](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx/tree/9359b251b8d9b8e2d63bada99013bb92eee3b087) của bên chuyển đổi. Bản này khác mô hình gốc được đánh giá kèm bộ giải mã và mô hình ngôn ngữ. Không dùng con số WER trong tên checkpoint làm số liệu của ứng dụng.
- Xác minh graph chỉ nhận một tensor ảnh, số trục, kiểu, kích thước và tên đầu ra. Kiểm tra chiều thời gian sau suy luận, số token và giá trị hữu hạn. CPU là đường chạy mặc định. [DirectML](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) dùng thực thi tuần tự, tắt memory pattern. Kiểm tra provider thực sự khởi tạo và thử lại bằng CPU khi có lỗi GPU.
- Không xác nhận mọi toán tử được thực thi trên GPU. Chữ “DirectML + CPU” chỉ phản ánh các provider khả dụng của phiên. Đo hoạt động NVML riêng, không gán chỉ số GPU Windows theo tên thiết bị NVIDIA.

## Câu ngắn

Hai adapter có cùng công tắc `short_phrases`. Với CTC, tối ưu giải mã áp dụng cho 8–40 ảnh sau khi lấy mẫu về 25 Hz. Cả hai dùng đúng mô hình đang chọn. Khi chọn giải mã ba nhánh tiếng Việt, phần tách đoạn ngắn vẫn áp dụng, phần xếp hạng dùng bộ giải mã ba nhánh. [Kiến trúc](ARCHITECTURE.md) giải thích cách tính điểm và [kết quả](SHORT_PHRASES.md) tách riêng lời chào, các câu khác và ảnh hưởng của khoảng nghỉ.

## Chuẩn hóa và điểm mốc

[MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python) dùng [tệp float16 phiên bản 1 của Google](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task), 3.758.596 byte, SHA-256 `64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff`. Gói này trả về mốc và tư thế, không tạo lời. Tối đa hai mặt, chỉ một mặt đủ điều kiện mới được đưa vào chuỗi.

Mốc mắt, mũi và miệng được căn theo [mặt tham chiếu của Auto-AVSR](https://github.com/mpc001/auto_avsr/blob/182b62837773ab01052d4ac21ef1d2203ea7d267/preparation/detectors/mediapipe/video_process.py). C++ cắt trực tiếp vùng xám 88×88 rồi tính `(pixel/255 − 0,421) / 0,165`. LIPVISION dùng trung bình 7 khung gần nhất, phép đồng dạng bình phương nhỏ nhất và ngắt đoạn khi thiếu hình kéo dài. Quy trình tham khảo có thể dùng bộ phát hiện khác, làm mượt cả hai phía và nội suy. Không khẳng định tương đương từng pixel hoặc từng token với phần mềm bên phát hành.

Giới hạn chiều dài thực tế do [bộ phân đoạn](ARCHITECTURE.md) đặt, ngắn hơn giới hạn tensor. Điểm log là điểm thô của đầu ra, không quy đổi thành xác suất đúng. Nhiều âm vị và thanh điệu tiếng Việt có thể có chuyển động môi giống nhau.

## Các lựa chọn đã xem xét

Chỉ đánh giá tài liệu và dạng phát hành cho những dòng dưới. Chưa đo RAM, tốc độ hoặc độ chính xác của chúng trên máy này.

| Nguồn | Khả năng và lý do chưa tích hợp |
|---|---|
| [AV-HuBERT](https://github.com/facebookresearch/av_hubert) | Có cách nhận diện chỉ hình với checkpoint tinh chỉnh phù hợp, hệ sinh thái fairseq và điều kiện sử dụng riêng của Meta. Checkpoint tự giám sát cơ sở chưa đủ để sinh lời. Không có chủ trương huấn luyện bổ sung |
| [Auto-AVSR upstream](https://github.com/mpc001/auto_avsr) | Có dòng VSR và AVSR. Chọn bản ONNX VSR INT8 có đầu vào đã mô tả rõ để tránh thêm runtime và mô hình ngôn ngữ lớn |
| [LipNet, bản Keras của rizkiarm](https://github.com/rizkiarm/LipNet) | Có mã MIT và tệp đã huấn luyện. GRID có cấu trúc câu và từ vựng hẹp, phụ thuộc nền Keras cũ. Không suy ra quyền đối với dữ liệu từ giấy phép mã |
| [Visual Conformer](https://arxiv.org/abs/2102.06657) | Kiến trúc kết hợp ResNet, CTC và attention, được dùng trong các họ mô hình nhận diện. Bài báo không tự cung cấp cam kết về ngôn ngữ hoặc giấy phép cho mọi checkpoint |
| [MultiVSR](https://github.com/Sindhu-Hegde/multivsr) | Nghiên cứu 13 ngôn ngữ, có checkpoint công khai. Hợp đồng decoder đa nhiệm khác các adapter đang kiểm chứng, chưa xác nhận hỗ trợ tiếng Việt tại đây |
| [ViSpeR](https://huggingface.co/tiiuae/visper) | Thẻ mô hình liệt kê 5 ngôn ngữ, báo cáo riêng VSR và AVSR. Không lấy tên đa ngôn ngữ làm bằng chứng có tiếng Việt |
| [ViCocktail](https://github.com/nguyenvulebinh/viCocktail) và [AV-HuBERT-CTC-Attention-VI](https://huggingface.co/nguyenvulebinh/AV-HuBERT-CTC-Attention-VI) | Có liên quan tiếng Việt. Chưa xác minh đồng thời được đường chạy chỉ hình, từ vựng, quyền sử dụng và hiệu năng trên máy này cho đúng bản trọng số |
| [Nghiên cứu VLR](https://zenodo.org/records/19709456) | Sử dụng vài clip và nhãn có sẵn cho kiểm thử. Không dùng tập này để huấn luyện, không coi bản phát hành dữ liệu là mô hình chạy được |

Chính sách của kho là chỉ bật một ngôn ngữ khi mô hình tương ứng có thật và adapter kiểm được hợp đồng. Nếu chỉ còn điểm mốc, ứng dụng tiếp tục đo chuyển động. Nếu cả tệp điểm mốc cũng thiếu, xem hình và trình sửa vẫn sử dụng được. Xem [cách thêm mô hình](MODEL_ADAPTERS.md).
