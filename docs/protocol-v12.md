# Giao thức v1.2

So sánh hồi cứu trên [LANL](https://csr.lanl.gov/data/cyber1/). Giữ nguyên mọi cửa sổ 5 phút theo máy nguồn đã được chấm ngày 13–30 ở v1.1. Mốc thời gian bắt đầu ở giây 1. Không suy diễn các ngày 31–58 là dữ liệu sạch khi tệp nhãn kết thúc trong ngày 30. Kết quả cũ đã được xem, cần thêm mạng độc lập trước khi triển khai.

## Học và hiệu chỉnh

- Cố định máy đã gặp theo log nguồn ngày 1–8 của v1.1. Loại máy ngoài danh sách khỏi cả học và chọn ngưỡng v1.2. Lịch sử hành vi cập nhật sau khi hoàn tất từng cửa sổ và được phép tích lũy với mọi máy, không xét nhãn. Máy mới nghĩa là mới đối với bước học, có thể đã có lịch sử trước lúc chấm. Không dùng định danh, thời gian tuyệt đối, nhãn hay điểm cũ làm đầu vào.
- Ngày 1–8 giữ 41 dương và 100.000 mẫu nền v1.1. Mở rộng tới hết ngày 9 trong các hàng đủ điều kiện của v1.1, giữ khoảng đệm 15 phút và loại mẫu nền trong ±3 cửa sổ của dương trên cùng máy. Bổ sung tối đa 16.000 nền ngẫu nhiên và 6.000 nền có xác thực người dùng sang máy khác mỗi ngày, không lấy trùng. Không đưa thêm dương giả. Kiểm tra không có phiên nhãn đi qua mốc mới.
- Hai nhánh Extra Trees, mỗi nhánh 128 cây sâu tối đa 16, tối thiểu 2 mẫu mỗi lá. Một nhánh xem toàn bộ đặc trưng, nhánh hành vi bỏ quy mô tổng thể và mức tích lũy của máy. Bổ sung các tín hiệu theo sự kiện về chuyển máy, đích mới, xác thực cục bộ, giao thức và tỷ lệ theo lịch sử. Trọng số dương từng mẫu tỷ lệ nghịch căn bậc hai số dương trên máy. Cân bằng tổng trọng số hai lớp. Lấy trung bình hai điểm. Đối chứng riêng với cách học v1.1 trên tập mở rộng.
- Chọn ngưỡng bằng phân vị trên nền ngày 10–12 từ giữa ngày 10, cách tập học ít nhất 12 giờ. Chỉ dùng nền từ các máy đã gặp, cùng điều kiện cho các mô hình hiệu chỉnh lại. Mục tiêu chính là tỷ lệ trên nền khi hiệu chỉnh v1.1 gốc (96 / 3.742.771). Báo thêm 1/10.000 và 1/1.000. Không tách nhóm đồng điểm. So sánh với v1.1 nguyên bản và v1.1 cùng quy tắc chọn ngưỡng. Khóa các ngưỡng trước khi chấm tập kiểm thử.
- Đối chứng tách từng máy có nhãn ngày 1–12. Với từng máy, loại toàn bộ hàng có máy đó làm nguồn khỏi mẫu học và hiệu chỉnh của hai bản, huấn luyện lại rồi chỉ chấm hàng kiểm thử của máy đó. Dùng chung tỷ lệ mục tiêu chính. Tách theo máy nguồn, lịch sử toàn mạng vẫn được cập nhật theo thời gian. Không gộp kết quả này vào thống kê của mô hình triển khai.

## Đánh giá

Báo Precision, Recall, F1, số cảnh báo nền và số lượt khớp nhãn trong 14 cảnh báo cao nhất mỗi ngày. Lặp lại theo máy đã gặp và máy mới. Kiểm tra quyết định mới, mất, trùng và bỏ sót. Nền chưa có nhãn có thể chứa hoạt động đáng ngờ. Báo riêng số mẫu dương, số máy và kết quả tách từng máy.

Một phiên quy ước gom các sự kiện Red Team khớp log theo cùng tài khoản nguồn và máy nguồn, bắt đầu phiên mới khi cách ít nhất 900 giây. Loại dòng nhãn trùng hoàn toàn. Không dùng tài khoản hay nhãn để chấm điểm. Chỉ ghi nhận phát hiện nếu có cảnh báo đúng máy và đúng cửa sổ chứa sự kiện đã khớp. Không lấy cảnh báo ở khoảng trống. Một cửa sổ có thể bao phủ nhiều phiên. Báo thêm độ bao phủ các cửa sổ riêng biệt. Độ trễ tính từ nhãn đầu đến cuối cửa sổ đầu tiên được cảnh báo trong phiên, chỉ trên phiên được tìm thấy. Đây là độ bao phủ phiên theo log, không phải số cuộc tấn công độc lập hay xác nhận đúng tài khoản. Không có nhãn phiên nền nên không suy ra Precision phiên.
