# Giao thức đánh giá v1.1

Giữ nguyên tệp nguồn, điểm và kết quả v1.0. Chốt giao thức này trước khi huấn luyện và đánh giá v1.1. Bộ kiểm thử cũ đã được nghiên cứu ở v1.0, nên phép so sánh là hồi cứu trên cùng dữ liệu. Cần một đợt dữ liệu độc lập để đánh giá khả năng khái quát.

## Đơn vị và tách tập

- Một máy nguồn trong 300 giây. Ngày 1–8 để học, 9–12 để hiệu chỉnh, 13–30 để so sánh. Dùng lại chính các hàng Parquet đã chấm ở v1.0 cho hai giai đoạn sau. Nối bằng cặp thời gian và mã máy. Không bỏ cửa sổ thiếu giao dịch tài khoản người dùng.
- Giữ nguyên quy tắc nền của v1.0 cho việc học, gồm vùng đệm và loại phiên vượt ranh giới. Dùng lại 100.000 mẫu nền cũ. Mô hình có giám sát nhận thêm toàn bộ mẫu dương hợp lệ ngày 1–8 sau khi bỏ phiên vắt ranh giới và khoảng đệm. Không dùng nhãn làm đặc trưng.
- Chỉ đọc lịch sử tới trước lúc cửa sổ đang xét bắt đầu. Dùng sự kiện của chính cửa sổ để dự đoán ở cuối 5 phút. Sau đó cập nhật lịch sử, kể cả trong giai đoạn kiểm thử, không dùng nhãn hay học lại tham số. Cửa sổ bị loại khỏi đánh giá vẫn là ngữ cảnh quá khứ nếu tại thời điểm đó hệ thống quan sát được.
- Phân biệt tài khoản nguồn dạng U kèm chữ số với tài khoản máy. Tính lịch sử các cặp tài khoản–máy nguồn, tài khoản–máy đích, máy nguồn–máy đích. Không đưa chuỗi tài khoản, mã máy, ngày, mã phiên, nhãn, vị trí dòng hay điểm v1.0 vào mô hình. Đếm quan hệ mới so với phần lịch sử đã quan sát trong bộ dữ liệu. Lịch sử giới hạn ở log LANL.

## Đối chứng

1. Điểm Isolation Forest v1.0 và ngưỡng gốc. Thêm một đối chứng giữ điểm và hiệu chỉnh lại ngưỡng.
2. Isolation Forest mới với 100 cây, 256 mẫu mỗi cây và lịch sử hành vi, cùng mẫu nền.
3. Extra Trees có giám sát với 11 đặc trưng v1.0 để tách hiệu ứng dùng nhãn khỏi hiệu ứng thêm lịch sử.
4. Phương án chính v1.1 là Extra Trees có cả đặc trưng cũ và lịch sử. Hai bản Extra Trees có 128 cây, độ sâu tối đa 16, tối thiểu 2 mẫu mỗi lá, cân bằng trọng số hai lớp, hạt giống 42. Điểm là giá trị xếp hạng, không diễn giải thành xác suất bị tấn công.

Chọn ngưỡng trên ngày 9–12 bằng F1 cao nhất trong giới hạn 1 cảnh báo trên 1.000 cửa sổ nền, xấp xỉ FPR hiệu chỉnh của v1.0. Khi hòa, chọn ít cảnh báo nền hơn rồi chọn ngưỡng cao. Xét các điểm phân biệt, tôn trọng các nhóm đồng điểm. Nếu không có ngưỡng khả thi bắt được dương, dùng ngưỡng rộng nhất vẫn thỏa ngân sách. Báo thêm chế độ ưu tiên Recall cao nhất với cùng ngân sách. Khóa cả hai và mã kiểm tra trước khi đọc kết quả ngày 13–30. Không điều chỉnh lại theo điểm test.

So sánh TP, FP trên nền, FN, TN, Precision, Recall, F1, FPR, số cảnh báo, số trường hợp mới tìm được và bị mất. Đánh giá riêng cùng mức tối đa 14 lượt mỗi ngày theo điểm giảm dần, phá hòa theo cửa sổ rồi mã máy. Tách chỉ số trên máy từng gặp và máy mới. Phân tích lỗi bằng số mẫu dương có vector giống hệt mẫu nền. Không xem toàn bộ nền là sạch đã xác nhận.

Tài liệu [LANL](https://csr.lanl.gov/data/cyber1/) mô tả định dạng, nhãn và giới hạn log. Tham khảo [Extra Trees](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.ExtraTreesClassifier.html) và [kiểm soát rò rỉ dữ liệu](https://scikit-learn.org/stable/common_pitfalls.html) của scikit-learn.
