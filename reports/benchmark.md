# Thử nghiệm trên log xác thực LANL

Tôi muốn biết mô hình có đưa được nhiều trường hợp đáng kiểm tra lên đầu hàng đợi hay không. Tôi lấy số cảnh báo trung bình mỗi ngày của quy tắc trên tập hiệu chỉnh rồi làm tròn xuống, được [14 lượt xem mỗi ngày](../results/audit.json). Tôi giữ mức đó khi so sánh các cách xếp hạng.

## Dữ liệu và cách tính

Tôi dùng [bộ dữ liệu LANL](https://csr.lanl.gov/data/cyber1/) cho phần này. Bộ log dài 58 ngày nhưng tệp nhãn Red Team kết thúc trong ngày 30. Tôi dùng 30 ngày đầu và giữ nguyên ngày 13–30 để so sánh các bản. Vì đã phân tích giai đoạn này ở v1.0, đây là phép so sánh hồi cứu.

- Mỗi mẫu gom hoạt động của một máy nguồn trong 5 phút. Trong 23.165.650 mẫu kiểm thử, 180 mẫu khớp nhãn Red Team.
- Một cảnh báo nền là cảnh báo trên mẫu chưa có nhãn dương. Khi tính Precision và F1, tôi tạm tính những cảnh báo này là FP. Chưa có người xác minh từng trường hợp.
- Khi đếm phiên, tôi ghép các sự kiện cùng tài khoản và máy nguồn, tách phiên nếu cách nhau từ 15 phút. Một cảnh báo chỉ được tính trúng ở cửa sổ chứa sự kiện đúng máy. Nhiều phiên có thể trùng cửa sổ.

## Vì sao quy tắc bỏ sót cả 180 mẫu?

Quy tắc yêu cầu ít nhất 10 lần xác thực thất bại trên từ 3 máy đích. [Kiểm tra lại log](../results/diagnostics.json) cho thấy 119 mẫu dương không có lần thất bại nào. Cả 180 đều dưới ngưỡng 10.

| Phương pháp | Mẫu trúng | Cảnh báo nền | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Quy tắc | 0 | 3.565 | 0% | 0% | 0% |
| Isolation Forest | 5 | 66.135 | 0,0076% | 2,78% | 0,0151% |
| Quy tắc hoặc Isolation Forest | 5 | 68.382 | 0,0073% | 2,78% | 0,0146% |
| Extra Trees v1.1 | 79 | 568 | 12,21% | 43,89% | 19,11% |
| Extra Trees v1.2 | 128 | 1.008 | 11,27% | 71,11% | 19,45% |

Ghép quy tắc với Isolation Forest tạo thêm 2.247 cảnh báo nền nhưng vẫn chỉ tìm được 5 mẫu dương. Tôi kiểm tra lại 11 đặc trưng đầu vào. [155/180 mẫu dương](../results/v11/audit.json) có giá trị giống hệt ít nhất một mẫu nền. Chỉ đổi ngưỡng sẽ không tách được những mẫu trùng điểm này.

Ở v1.1, tôi bổ sung lịch sử quan hệ giữa tài khoản, máy nguồn và máy đích. Chẳng hạn, C17693 ở ngày 13, khoảng 99, chỉ có ba sự kiện. Hai lượt liên hệ tới đích mới đối với tài khoản. v1.0 bỏ sót, v1.1 phát cảnh báo. Ngược lại, cả năm mẫu mà v1.0 phát hiện đều bị v1.1 bỏ sót.

## Tăng dữ liệu hay tăng số đặc trưng?

Tập học mở rộng từ 100.000 mẫu nền và 41 mẫu dương lên 298.000 mẫu nền và 147 mẫu dương. Cả 106 mẫu dương bổ sung đều đến từ C17693.

| Thử nghiệm cùng cách chọn ngưỡng | Mẫu trúng | Cảnh báo nền | F1 | Khớp nhãn trong số lượt xem |
|---|---:|---:|---:|---:|
| v1.1 chọn lại ngưỡng | 127 | 1.782 | 12,16% | 20/235 |
| 53 đặc trưng cũ, tập học mở rộng | 163 | 1.286 | 20,01% | 51/223 |
| v1.2 với 109 đặc trưng | 128 | 1.008 | 19,45% | 46/215 |

Cách học cũ trên tập mở rộng tìm thêm 35 mẫu dương so với v1.2, đổi lại có thêm 278 cảnh báo nền. Đây là phương án tôi muốn kiểm tra thêm trên dữ liệu độc lập. Tôi giữ nguyên ngưỡng v1.2 đã chọn trước khi chấm tập kiểm thử.

Với ngưỡng gốc của từng phiên bản, số lượt khớp nhãn trong danh sách ưu tiên tăng từ 20/208 lên 46/215. Hai kết quả này tương ứng 9,62% và 21,40%. Trong khi đó, Precision trên toàn bộ hàng đợi giảm từ 12,21% xuống 11,27%. Danh sách ngắn có ích hơn trong phép thử này, nhưng điều đó không có nghĩa mọi cảnh báo đều chính xác hơn.

## Thử trên máy chưa gặp

Trong 411 dòng nhãn của giai đoạn kiểm thử, tôi loại 2 dòng không khớp và 24 dòng trùng. Còn 385 sự kiện thuộc 183 phiên. v1.1 tìm thấy 74 phiên. v1.2 tìm thấy 139, trong đó 138 thuộc C17693. Khi loại C17693 khỏi tập học và tập chọn ngưỡng, v1.2 chỉ còn tìm được 5/169 phiên của máy này, so với 22/169 của v1.1.

Chỉ một máy mới có nhãn dương là C22409. Với ngưỡng mặc định, hai bản cùng bỏ sót cả 4 mẫu thuộc 3 phiên. Khi tăng độ nhạy, v1.2 tìm đủ 3 phiên nhưng phát sinh 6.338 cảnh báo nền trong nhóm máy mới. Nếu chỉ xem 1.000 mẫu có điểm cao nhất trong nhóm, cả hai bản đều không trúng phiên nào.

![Kết quả khi lần lượt bỏ từng máy nguồn khỏi tập học](../screenshots/v12-may-moi.png)

Tôi chỉ dùng điểm để xếp thứ tự xem xét trong bài thực hành. Cần thêm máy nguồn có nhãn và một giai đoạn kiểm thử mới trước khi đề xuất tự động phản ứng.

## Dữ liệu đối chiếu

| Giai đoạn | Phương pháp | Kết quả |
|---|---|---|
| v1.0 | [Quy tắc và Isolation Forest](../docs/protocol.md) | [Số đếm](../results/evaluation.json) · [Đối chiếu](../results/audit.json) |
| v1.1 | [Lịch sử hành vi](../docs/protocol-v11.md) | [Các ví dụ và điểm](../results/v11/evaluation.json) |
| v1.2 | [Tách máy và phiên](../docs/protocol-v12.md) | [Theo ngày](../results/v12/evaluation.json) · [Kiểm tra độc lập](../results/v12/audit.json) · [Xếp hạng](../results/v12/budget.json) |

[Chạy lại thí nghiệm](../docs/Reproduce.md) · [Điều tra Windows](README.md)
