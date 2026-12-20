# HS-001 | Tác vụ bị xóa sau một giây

**Giữ mức ưu tiên cao. Chưa đủ bằng chứng để kết luận tác vụ đã chạy.**

Trong tám sự kiện Windows mẫu, có năm sự kiện sinh cảnh báo. Tôi chọn phân tích ba bản ghi trên PC-01 vì chúng giúp trả lời câu hỏi tác vụ T01 đã tồn tại trong bao lâu.

## Ba bản ghi tôi dùng

Thời gian dưới đây tính theo UTC, ngày 12/01/2026. Máy, tài khoản và phiên đã được thay bằng mã PC-01, U01 và S01.

| Giờ | Mã log | Event ID | Quan sát |
|---|---|---:|---|
| 09:00:01.1234567 | E1 | 1102 | Nhật ký Security bị xóa. |
| 09:00:02.1234567 | E2 | 4698 | T01 được tạo. Quy tắc khớp với cấu hình ẩn và tài khoản SYSTEM. |
| 09:00:03.1234567 | E3 | 4699 | Tác vụ cùng tên bị xóa. |

Nếu chỉ đọc [danh sách cảnh báo](../examples/demo/alerts.json), tôi sẽ bỏ qua E3. Khi mở [nhật ký gốc](../examples/demo/events.json), tôi thấy E3 trùng máy, tài khoản, phiên và tên tác vụ với E2. Hai mốc cách nhau đúng một giây.

Ba giây sau E3, cùng máy có thay đổi Registry ở E6. Bản ghi này thiếu mã phiên đăng nhập. Tôi giữ nó ở hồ sơ riêng vì thời gian gần nhau chưa đủ để quy hai hoạt động cho cùng một phiên.

## Vì sao vẫn cần kiểm tra

[Kết quả tra cứu IOC](../examples/demo/enriched_alerts.json) ghi nhận E1 không có IOC, còn E2 bị hạn chế tra cứu. Cả hai đều thiếu điểm. Tôi giữ mức ưu tiên cao của E1.

Một tác vụ bảo trì cũng có thể được tạo rồi xóa ngay. Tôi sẽ đối chiếu phiếu thay đổi của ca trực, lịch sử Task Scheduler và nhật ký tạo tiến trình trong khoảng thời gian trên. Nếu không có thay đổi được phê duyệt, tôi sẽ chuyển hồ sơ cho người phụ trách máy để xác minh. Đây là dữ liệu mô phỏng. Tôi không thực hiện cô lập máy.

## Thử bỏ E3 khỏi báo cáo

Tôi dùng cùng một kịch bản duyệt trên cơ sở dữ liệu tạm rồi xuất hai lần. [Bản có E3](HS-001.md) ghi thời gian tồn tại của T01. [Bản bỏ E3](HS-001-without-E3.md) chỉ còn bằng chứng tạo tác vụ và xóa nhật ký. Nhận định về một giây bị loại vì thiếu nguồn dẫn.

Chạy `python -m tools.replay_case` để tạo lại hai tệp trong `local/replay/`. [Bài kiểm thử](../tests/test_reports.py) so sánh toàn bộ nội dung với bản đã lưu.

![Báo cáo từ giao diện điều tra](../screenshots/05-bao-cao.png)

## Mã đối chiếu trong dữ liệu mẫu

- E1 `ev-575eb0926f47b286b4c75938`
- E2 `ev-e6c5c37a7d865c77840a36a0`
- E3 `ev-dabc2dc5f7dd9b5dce1f7d1b`

[Báo cáo dự án bằng tiếng Anh](../REPORT.md) · [Thử nghiệm phát hiện trên log LANL](benchmark.md)
