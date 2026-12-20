# Lộ trình LIPVISION

Mục tiêu là theo dõi môi và tạo phụ đề từ ảnh động có quyền xử lý. Không huấn luyện, sử dụng micro, cài dịch vụ hay đóng gói ứng dụng. Chỉ người dùng khởi động chương trình. Báo cáo trạng thái và các giới hạn nghiệm thu được duy trì trong IMPLEMENTATION_STATUS.md.

| Giai đoạn | Điểm kiểm tra |
|---|---|
| 01. Môi trường | Kiểm kê không mở camera, xác định Python và C++ khả dụng |
| 02. Mô hình | Xác minh nguồn, trọng số, vocabulary, đầu vào, thử suy luận riêng |
| 03. Kiến trúc | Tách giao diện, cơ chế lấy hình, phân tích và mô hình |
| 04. Khởi tạo | Chốt thư viện theo mã băm, một lệnh khởi động, không đóng gói |
| 05. Native | Kiểm thử ABI, bộ đệm hữu hạn, căn chỉnh và xử lý chuỗi |
| 06. Nhận diện | Landmark, phân đoạn theo thời gian, CTC, kiểm tra lỗi |
| 07. Giao tiếp | Kiểm tra bộ nhớ, hàng đợi, hủy và đóng |
| 08. Giao diện | Kiểm tra các thành phần Qt ngoài màn hình |
| 09. Tích hợp | Video thật, phụ đề, cấu hình, lịch sử, chẩn đoán |
| 10. Tối ưu | Đo độc lập từng thành phần và tài nguyên trên máy |
| 11. Kiểm thử | Lỗi đầu vào, phục hồi, đồng thời, hoạt động offline |
| 12. Bàn giao | Tài liệu sử dụng, giới hạn và số đo thực tế |

TESTED chỉ áp dụng cho phạm vi nêu trong TEST_REPORT.md. Dùng IMPLEMENTED cho chức năng đã viết nhưng chưa nghiệm thu trực tiếp, BLOCKED cho vướng mắc kỹ thuật, PENDING cho phần chưa làm, IN_PROGRESS cho phần đang làm và FAILED cho phép thử còn lỗi.
