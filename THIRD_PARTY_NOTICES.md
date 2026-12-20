# Nguồn và điều kiện sử dụng bên thứ ba

Kiểm kê ngày 19/12/2026 cho mã nguồn và bộ thử LIPVISION. [Danh sách gói đã khóa](requirements.txt) ghi từng phiên bản và SHA-256 wheel Windows x64. Giấy phép mã, tệp mô hình, dữ liệu huấn luyện và tệp thử có thể khác nhau. Tài liệu này ghi lại các nguồn, không cấp thêm quyền. Trước khi phân phối, cần giữ các thông báo và bản giấy phép tương ứng, kiểm tra lại quyền đối với từng thành phần và nội dung.

## Tài nguyên nhận diện

| Tài nguyên | Ghi nhận và phạm vi |
|---|---|
| [VietLip SO17](https://github.com/ntthienphuc/Vietlip/releases/tag/vietlip-1.10.5-so17) | ntthienphuc, bản `vietlip-1.10.5-so17`. [API phát hành](https://api.github.com/repos/ntthienphuc/Vietlip/releases/tags/vietlip-1.10.5-so17) cung cấp mã băm checkpoint. [Tokenizer](https://github.com/ntthienphuc/Vietlip/tree/bd853c7497630b17f1dff8df9e92d9b54124099b/server/assets/tokenizers) tại revision `bd853c74`. Trường license của [kho GitHub](https://api.github.com/repos/ntthienphuc/Vietlip) trả về null khi kiểm tra. Chưa xác minh được quyền phân phối lại hoặc thương mại hóa các tệp. Chỉ thử tại máy, không đưa trọng số, tokenizer hay mã máy chủ của tác giả vào mã nguồn bàn giao. |
| [Auto-AVSR ONNX INT8](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx) | Bản chuyển đổi của eschmechel tại [revision 9359b251](https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx/tree/9359b251b8d9b8e2d63bada99013bb92eee3b087). Nguồn [Auto-AVSR](https://github.com/mpc001/auto_avsr) của Pingchuan Ma và cộng sự, ICASSP 2023. Mã nguồn gốc Apache-2.0. Thẻ mô hình ghi trọng số kế thừa điều kiện nghiên cứu phi thương mại của LRS3, BBC và TED. Bản ONNX và token chỉ lưu cục bộ. |
| [Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python) | Google MediaPipe Tasks. [Gói float16 số 1](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task) cho 478 điểm mốc và tư thế. [Mã MediaPipe](https://github.com/google-ai-edge/mediapipe) Apache-2.0. Đối chiếu thẻ và điều khoản riêng của tài nguyên khi phân phối. |
| [Mặt tham chiếu 256 px](https://github.com/mpc001/auto_avsr/blob/182b62837773ab01052d4ac21ef1d2203ea7d267/preparation/detectors/mediapipe/20words_mean_face.npy) | Bốn cặp số trung bình của hai mắt, mũi và miệng được tính từ các khoảng mốc 36–41, 42–47, 31–35, 48–67 trong tệp. [vision.cpp](cpp/src/vision.cpp) dùng các giá trị này trong phép căn chỉnh. Tệp .npy gốc không đi kèm. |

Mặt tham chiếu có SHA-256 `dbf68b2044171e1160716df7c53e8bbfaa0ee8c61fb41171d04cb6092bb81422`, trùng [bản ở dự án TCN](https://github.com/mpc001/Lipreading_using_Temporal_Convolutional_Networks/blob/master/preprocessing/20words_mean_face.npy). Copyright (c) 2020, Pingchuan Ma. [Thông báo và điều kiện gốc](https://github.com/mpc001/Lipreading_using_Temporal_Convolutional_Networks/blob/master/LICENSE) có yêu cầu giữ thông báo, điều kiện, miễn trừ, không ngụ ý tác giả bảo trợ và giới hạn liên quan nghiên cứu, nguyên mẫu và nội dung BBC. Xem cả [ghi chú tài nguyên của VietLip](https://github.com/ntthienphuc/Vietlip/blob/bd853c7497630b17f1dff8df9e92d9b54124099b/server/assets/README.md). Chưa có kết luận cho phép dùng thương mại quy trình này.

Mã băm tài nguyên được ghi trong [danh mục tiếng Việt](models/manifests/vietlip-so17.json), [danh mục tiếng Anh](models/manifests/auto-avsr-en.json) và [registry.py](python/lipvision/registry.py). Các bản tải trên máy được tách khỏi những tệp nguồn trong Git.

## Mẫu chỉ dành cho kiểm tra

- [Các đoạn kiểm tra câu ngắn](benchmarks/short_samples.json) gồm 36 cặp video và nhãn từ phần 4 của [VLR](https://zenodo.org/records/19709456) theo CC BY 4.0, trong đó một cặp đã dùng ở lượt sáu video. Ghi công nhóm tác giả VLR bên dưới. Lấy phần đầu theo mốc từ trong CSV, có phép thử lặp hình đầu và cuối. Không sửa nhãn nguồn.
- [MIRACL-VC1](https://abenhamadou.github.io/miraclvc1/) của Ahmed Rekik, Achraf Ben-Hamadou và Walid Mahdi. Tham khảo *An adaptive approach for lip-reading using image and depth data*, Multimedia Tools and Applications 75, 8609–8636 (2016). **Chỉ dùng cho nghiên cứu**. Thử cục bộ 90 chuỗi ảnh màu, hai lượt đầu của các từ 08, 09 và 10 cho 15 người. Dùng [bản lưu trên Kaggle](https://www.kaggle.com/datasets/apoorvwatsky/miraclvc1) để lấy từng đoạn nén, giữ nguyên JPEG trong bộ đệm có tiền tố độ dài. Không dùng ảnh chiều sâu, không đóng gói hay phát hành lại ảnh. Việc tồn tại bản lưu không cấp thêm quyền sử dụng.
- Hai nguồn trên chỉ dùng để đánh giá [quy trình đọc câu ngắn](docs/SHORT_PHRASES.md). Ứng dụng không truy cập các mẫu kiểm tra trong lúc nhận diện, không dùng mẫu để huấn luyện và không gửi hình người dùng đi.

- **A Large-Scale Vietnamese Lip-Reading Dataset for Visual Speech Recognition**. Nguyen Quoc, Trung · Pham Thi Thao Nguyen · Nguyen Ngoc Gia, Ninh · Dam Nguyen Quynh, Hoa · Truong Hoang, Vinh · Simon, Bilik · Sindelar, Matej · Stefansky, Jakub · Martinek, Radek · Petr, Bilik. Zenodo, 2026. [DOI 10.5281/zenodo.19709456](https://doi.org/10.5281/zenodo.19709456), [metadata](https://zenodo.org/api/records/19709456), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Lấy sáu cặp video và nhãn ở đầu các phần 1–6, đổi tên trong bộ nhớ đệm, giải mã, căn chỉnh và tính thống kê. Có xem xét riêng một mẫu phần 7 trong bước khảo sát. Không huấn luyện, không phát hành lại video hoặc nhãn. Nhãn ASR có thể sai.
- **Centers for Disease Control and Prevention, Hoa Kỳ**. [60sec PSA by Wes Studi](https://commons.wikimedia.org/wiki/File:60sec_PSA_by_Wes_Studi.webm) và [Wes Studi – Antivirals](https://commons.wikimedia.org/wiki/File:Wes_Studi-_Antivirals.webm). Trang nguồn ghi tác phẩm của chính phủ liên bang thuộc phạm vi công cộng tại Hoa Kỳ. [Bản lời CDC](https://archive.cdc.gov/www_cdc_gov/digital-social-media-tools/cdctv/anti-virals-60/antivirals-60-sec-transcript.html) cho video thứ hai, bỏ nhãn vai và chuẩn hóa khoảng trắng khi đối chiếu.
- **The White House, Hoa Kỳ**. [Weekly Address ngày 25/07/2015](https://commons.wikimedia.org/wiki/File:2015-07-25_President_Obama%27s_Weekly_Address.webm), bản 480p chuyển mã bởi Wikimedia Commons. Trang nguồn ghi phạm vi công cộng tại Hoa Kỳ. [Bản phụ đề](https://commons.wikimedia.org/wiki/TimedText:2015-07-25_President_Obama%27s_Weekly_Address.webm.en.srt) được tách khỏi định dạng SRT khi so sánh. Xem [lịch sử đóng góp](https://commons.wikimedia.org/w/index.php?title=TimedText:2015-07-25_President_Obama%27s_Weekly_Address.webm.en.srt&action=history) và [điều kiện văn bản Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia). Không đưa phụ đề gốc vào báo cáo.

[scripts/samples.py](scripts/samples.py) chứa địa chỉ, tên mục và SHA-256 mẫu. Tải chỉ theo yêu cầu kiểm thử riêng. Nội dung truyền thông, bản lời và ảnh có mặt người trong lúc thử nằm ngoài mã nguồn. Không suy ra sự ủng hộ từ bất kỳ tác giả hoặc người xuất hiện trong video nào. Chỉ dùng nguyên liệu có quyền xử lý và tôn trọng quyền riêng tư.

## Thư viện và công cụ

Đối chiếu thông tin của wheel đã dùng trong `.work/lib-*/`, các tệp `*.dist-info/licenses/`, `LICENSE*`, `NOTICE*`, `METADATA` và tài liệu của từng dự án. Danh mục tóm lược theo gói chính, thư viện được liên kết hoặc đóng kèm có thể kèm điều kiện khác.

| Thành phần | Điều kiện ghi nhận |
|---|---|
| [CPython](https://docs.python.org/3/license.html) 3.12 và [SQLite](https://www.sqlite.org/copyright.html) | PSF-2.0 và thông báo đi kèm Python, SQLite thuộc phạm vi công cộng theo tác giả |
| [PySide6 Essentials và Shiboken6](https://doc.qt.io/qtforpython-6/licenses.html) 6.10.2 | Metadata ghi LGPL-3.0-only hoặc GPL-2.0-only hoặc GPL-3.0-only. Xem thêm giấy phép từng mô-đun Qt |
| [PyAV](https://github.com/PyAV-Org/PyAV/blob/main/LICENSE.txt) 16.1.0 | BSD-3-Clause. Thư viện avcodec trong wheel trên máy báo LGPL v3 trở lên qua `avcodec_license()`. [Điều kiện FFmpeg](https://ffmpeg.org/legal.html) phụ thuộc cấu hình và codec liên kết |
| [OpenCV contrib](https://pypi.org/project/opencv-contrib-python/) 4.13.0.92 | Metadata Apache-2.0. Xem `LICENSE.txt` và `LICENSE-3RD-PARTY.txt` trong gói, gồm thư viện đa phương tiện đi kèm |
| [MediaPipe](https://github.com/google-ai-edge/mediapipe) 0.10.33, [SentencePiece](https://github.com/google/sentencepiece) 0.2.3 | Apache-2.0 |
| [PyTorch](https://github.com/pytorch/pytorch/blob/main/LICENSE) 2.16.0 | Wheel khai báo Apache-2.0, Apache-2.0 WITH LLVM-exception, BSD-2-Clause, BSD-3-Clause, BSL-1.0, ISC, MIT và Zlib |
| [ONNX Runtime DirectML](https://github.com/microsoft/onnxruntime) 1.24.4 | MIT cho ONNX Runtime. [DirectML](https://github.com/microsoft/DirectML) và thành phần hệ thống theo điều kiện riêng của Microsoft |
| [NumPy](https://numpy.org/doc/stable/license.html) 2.2.6, [psutil](https://github.com/giampaolo/psutil) 7.2.2 | BSD-3-Clause, thêm các thông báo của thư viện số đi kèm |
| absl-py, flatbuffers, tzdata | Apache-2.0 |
| contourpy, cycler, fsspec, Jinja2, kiwisolver, MarkupSafe, mpmath, networkx, protobuf, pycparser, python-dateutil, sympy | Các biến thể BSD theo gói |
| filelock, fonttools, pyparsing, setuptools, sounddevice | MIT. sounddevice là phụ thuộc khai báo, không mở luồng thu tiếng trong LIPVISION |
| cffi, pillow, packaging, typing-extensions | Lần lượt MIT-0, MIT-CMU, Apache-2.0 hoặc BSD-2-Clause, PSF-2.0 |
| [matplotlib](https://matplotlib.org/stable/project/license.html) | Giấy phép riêng của Matplotlib và thông báo đi kèm |
| [GCC](https://gcc.gnu.org/onlinedocs/libstdc++/manual/license.html), MinGW-w64, UCRT | Công cụ biên dịch và thư viện chạy có điều kiện riêng. Bộ thử dùng g++ UCRT64 liên kết tĩnh runtime GCC với ngoại lệ GCC Runtime Library Exception khi áp dụng |
| Windows Media Foundation, NVML | API Windows có sẵn và thư viện tùy chọn của trình điều khiển NVIDIA. Không kèm trình điều khiển hoặc cài lại hệ thống |
