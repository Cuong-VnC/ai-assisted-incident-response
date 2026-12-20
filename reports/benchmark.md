# Xếp hạng cảnh báo trên log xác thực LANL

Nếu mỗi ngày chỉ kiểm tra được 14 cảnh báo thì có bao nhiêu cảnh báo khớp nhãn Red Team? Tôi lấy giới hạn này từ số cảnh báo trung bình mỗi ngày của quy tắc trên tập hiệu chỉnh, làm tròn xuống. Mỗi ngày, tôi chỉ xếp hạng những mẫu vượt ngưỡng. Có ngày danh sách ngắn hơn 14 mục.

| Kết quả trong 18 ngày | v1.1 | v1.2 |
|---|---:|---:|
| Cảnh báo được chọn để xem | 208 | 215 |
| Trong đó khớp nhãn | 20 | 46 |
| Tỷ lệ khớp trong danh sách đã chọn | 9,62% | 21,40% |

Nếu xem toàn bộ hàng đợi thì kết quả lại khác. Tỷ lệ khớp giảm từ 12,21% xuống 11,27%. Phiên bản mới đưa được nhiều mẫu có nhãn lên đầu danh sách, đồng thời tạo thêm 440 cảnh báo trên những mẫu chưa có nhãn.

## Cách chia dữ liệu

[Bộ log LANL](https://csr.lanl.gov/data/cyber1/) kéo dài 58 ngày. Tệp nhãn Red Team dừng ở ngày 30 nên tôi dùng 30 ngày đầu. Các phiên bản cùng được đánh giá trên ngày 13–30. Tôi đã xem kết quả của giai đoạn này từ v1.0, vì vậy cần một tập dữ liệu khác để kiểm tra khả năng áp dụng cho mạng mới.

Mỗi mẫu gồm 5 phút hoạt động của một máy nguồn. Trong [23.165.650 mẫu kiểm thử](../results/v12/audit.json), chỉ 180 mẫu khớp nhãn. Tôi gọi phần còn lại là nền. Khi tính Precision và F1, mỗi cảnh báo trên nền được tính là một dương tính giả (FP). Tôi chưa xác minh từng cảnh báo đó.

## Vì sao quy tắc bỏ sót cả 180 mẫu?

Quy tắc yêu cầu ít nhất 10 lần xác thực thất bại trên ít nhất 3 máy đích. [119 mẫu có nhãn](../results/diagnostics.json) không có lần thất bại nào. Cả 180 mẫu đều dưới ngưỡng 10.

| Phương pháp | Mẫu khớp nhãn | Cảnh báo nền | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Quy tắc | 0 | 3.565 | 0% | 0% | 0% |
| Isolation Forest | 5 | 66.135 | 0,0076% | 2,78% | 0,0151% |
| Quy tắc hoặc Isolation Forest | 5 | 68.382 | 0,0073% | 2,78% | 0,0146% |
| Extra Trees v1.1 | 79 | 568 | 12,21% | 43,89% | 19,11% |
| Extra Trees v1.2 | 128 | 1.008 | 11,27% | 71,11% | 19,45% |

Khi ghép thêm quy tắc vào Isolation Forest, số cảnh báo nền tăng 2.247 nhưng số mẫu phát hiện vẫn là 5. Tôi kiểm tra 11 đặc trưng ban đầu và thấy [155/180 mẫu có nhãn](../results/v11/audit.json) trùng toàn bộ giá trị với ít nhất một mẫu nền. Thay đổi ngưỡng không thể tách hai mẫu có cùng điểm.

Vì vậy tôi bổ sung lịch sử đăng nhập của tài khoản trên từng máy. Ví dụ, trong [cửa sổ thứ 99 của ngày 13](../results/v11/evaluation.json) (`examples.added[0]`), máy C17693 có ba lượt xác thực. Hai lượt đến máy đích mà tài khoản chưa từng truy cập trong phần log trước đó. v1.1 phát hiện mẫu này, nhưng lại bỏ sót cả năm mẫu mà v1.0 đã tìm thấy.

## Tăng dữ liệu hay thêm đặc trưng?

Tôi tăng tập huấn luyện từ 100.000 mẫu nền và 41 mẫu có nhãn lên 298.000 mẫu nền và 147 mẫu có nhãn. Trong đó, [140/147 mẫu có nhãn](../results/v12/evaluation.json) thuộc riêng C17693. Để so sánh các phương án dưới đây, tôi dùng chung cách chọn ngưỡng. Vì vậy hàng đầu tiên khác kết quả v1.1 với ngưỡng gốc ở đầu báo cáo.

| Phương án | Mẫu khớp nhãn | Cảnh báo nền | F1 | Khớp nhãn trong số lượt xem |
|---|---:|---:|---:|---:|
| v1.1 chọn lại ngưỡng | 127 | 1.782 | 12,16% | 20/235 |
| 53 đặc trưng cũ, tập học mở rộng | 163 | 1.286 | 20,01% | 51/223 |
| v1.2 với 109 đặc trưng | 128 | 1.008 | 19,45% | 46/215 |

Trên tập huấn luyện mở rộng, mô hình 53 đặc trưng tìm thêm 35 mẫu có nhãn so với v1.2 và tạo thêm 278 cảnh báo nền. Nếu lặp lại thí nghiệm trên dữ liệu khác, tôi sẽ giữ mô hình đơn giản này để so sánh.

## Kết quả phụ thuộc vào máy nào?

Trong 411 dòng nhãn ở giai đoạn kiểm thử, 2 dòng không khớp log và 24 dòng trùng. Tôi gom 385 sự kiện còn lại thành 183 phiên theo tài khoản và máy nguồn. Hai sự kiện cách nhau từ 15 phút thuộc hai phiên khác nhau. Một cảnh báo được tính cho phiên nếu trùng máy và trùng cửa sổ chứa sự kiện có nhãn. Nhiều phiên có thể nằm trong một cửa sổ.

v1.1 phát hiện 74 phiên. v1.2 phát hiện 139 phiên, trong đó **138 phiên thuộc C17693**. Tôi huấn luyện lại sau khi loại máy này khỏi cả tập học và tập chọn ngưỡng. Trên 169 phiên của C17693, v1.2 chỉ còn phát hiện 5 phiên, còn v1.1 phát hiện 22 phiên.

![Kết quả trên máy mới và khi huấn luyện lại sau khi bỏ từng máy](../docs/images/held-out-hosts.png)

Trong nhóm máy chưa xuất hiện ở 8 ngày đầu, chỉ C22409 có nhãn Red Team. Cả hai mô hình mặc định đều bỏ sót 4 cửa sổ thuộc 3 phiên của máy này. Khi hạ ngưỡng, v1.2 phát hiện 3/4 cửa sổ, đủ để bao phủ cả 3 phiên, kèm theo 6.338 cảnh báo nền.

Tôi kiểm tra thêm [thứ hạng của bốn cửa sổ](../results/v12/budget.json). Cửa sổ đầu tiên có nhãn đứng thứ 2.190 ở v1.1 và thứ 3.290 ở v1.2. Nếu chỉ xem 1.000 mẫu điểm cao nhất của nhóm máy mới trong cả kỳ thì vẫn bỏ sót cả ba phiên.

## Dữ liệu đối chiếu

| Giai đoạn | Phương pháp | Kết quả |
|---|---|---|
| v1.0 | [Quy tắc và Isolation Forest](../docs/protocol.md) | [Số đếm](../results/evaluation.json) · [Đối chiếu](../results/audit.json) |
| v1.1 | [Lịch sử hành vi](../docs/protocol-v11.md) | [Các ví dụ và điểm](../results/v11/evaluation.json) |
| v1.2 | [Tách máy và phiên](../docs/protocol-v12.md) | [Theo ngày](../results/v12/evaluation.json) · [Kiểm tra độc lập](../results/v12/audit.json) · [Xếp hạng](../results/v12/budget.json) |

[Chạy lại thí nghiệm](../docs/Reproduce.md) · [Điều tra Windows](README.md)
