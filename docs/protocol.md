# Giao thức thực nghiệm LANL v1.0

Quyết định trước khi học mô hình, căn cứ duy nhất là phân bố thời gian trong 749 dòng nhãn. Ngày 30 là ngày cuối có hoạt động đánh dấu. Phương án 43–58 trong bản đề xuất không đo được recall. Thí nghiệm chính giới hạn ở ngày 1–30. Dùng ngày 1–8 để học, 9–12 để hiệu chỉnh, 13–30 để kiểm thử. Không dùng ngày 31–58 để thay thế âm tính đã xác nhận.

Đơn vị là máy nguồn trong 300 giây tính từ giây 1. Đối chiếu nhãn bằng giây, tài khoản nguồn, máy nguồn và đích. Dùng tất cả loại bản ghi xác thực kể cả LogOff. Chỉ đếm máy đích dạng C và số cho đặc trưng máy. Loại cửa sổ nghi có nhãn nhưng không khớp. Bỏ 900 giây hai bên ranh giới và các cửa sổ máy chồng phiên tài khoản vượt ranh giới, khoảng cách liên tiếp dưới 900 giây. Loại thêm vùng 15 phút quanh cửa sổ dương cùng máy khỏi tập học. Nền là nhóm chưa có nhãn dương đã biết.

Lấy mẫu đều không hoàn lại tối đa 100.000 cửa sổ nền train, hạt 42. Isolation Forest 100 cây, mỗi cây tối đa 256 mẫu. Dùng điểm âm của score_samples. Thử phân vị 99%, 99,5%, 99,9% trên nền validation. Giới hạn 5 cảnh báo trên 1.000 cửa sổ nền, tối ưu recall rồi ưu tiên FPR thấp và ngưỡng cao. Quy tắc A cần ít nhất 10 lần thất bại trên ít nhất 3 máy đích có thất bại. B là mô hình ở ngưỡng đã chọn. C là hợp của A và B. Không dùng ID hay nhãn làm đặc trưng. Đánh giá số dương tìm thêm và khối lượng cảnh báo.

So sánh phụ ở cùng ngân sách mỗi ngày bằng trung bình số cảnh báo quy tắc mỗi ngày validation, làm tròn xuống và tối thiểu một lượt. Xếp quy tắc theo lần thất bại rồi số đích có lỗi, ML theo điểm và kết hợp theo đồng thuận rồi điểm. Chỉ xếp các mẫu vượt ngưỡng tương ứng. Phá hòa theo thời gian rồi mã máy.

Nguồn [LANL 2015](https://csr.lanl.gov/data/cyber1/) của Alexander D. Kent. [Bản sao công khai](https://huggingface.co/datasets/Taqui/lanl-cyber-datasets/tree/26b44e74f7ee7fd76acd37c1bef97064a423c977/lanl-2015).
