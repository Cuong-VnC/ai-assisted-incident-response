# HS-001 · Tác vụ T01 tồn tại một giây

**Ưu tiên cao. Chưa xác định được T01 có chạy hay không.**

Trong [danh sách cảnh báo](../examples/demo/alerts.json), tôi thấy một tác vụ ẩn được tạo với quyền SYSTEM. Khi tìm tên tác vụ trong [nhật ký Windows](../examples/demo/events.json), tôi thấy thêm bản ghi xóa tác vụ ngay sau đó. Bản ghi này không tạo cảnh báo.

## Ba bản ghi trên PC-01

Dữ liệu mô phỏng ngày 12/01/2026, giờ UTC. Trong ứng dụng, U01 là tài khoản tạo tác vụ, S01 là phiên đăng nhập và T01 là tên thay thế cho `\LAB_Demo_Inventory`.

| Giờ | Mã | Event ID | Nội dung |
|---|---|---:|---|
| 09:00:01.1234567 | E1 | 1102 | Nhật ký Security bị xóa. |
| 09:00:02.1234567 | E2 | 4698 | T01 được tạo với cấu hình ẩn và tài khoản thực thi là SYSTEM. |
| 09:00:03.1234567 | E3 | 4699 | Tác vụ cùng tên bị xóa. |

E2 và E3 trùng máy, tài khoản, mã phiên `0x1234` và tên tác vụ. Hai mốc cách nhau đúng một giây. E1 xảy ra trước đó, nhưng ba bản ghi này chưa cho biết lý do xóa nhật ký.

Lúc 09:00:06, máy có thêm một thay đổi Registry (E6). Tôi mở **Diễn biến → Cùng máy** để kiểm tra. E6 thiếu mã phiên nên tôi giữ cảnh báo đó ở hồ sơ HS-002.

## Quyết định

Tôi giữ mức ưu tiên cao vì hai cảnh báo trong hồ sơ cùng ở mức này, gồm xóa nhật ký (E1) và nội dung PowerShell đáng ngờ (E5). [Kết quả đối chiếu IOC](../examples/demo/enriched_alerts.json) cho biết E1 không có IOC, còn E2 bị hạn chế tra cứu. Ô điểm trống ở đây không có nghĩa là 0 điểm.

Một tác vụ kiểm kê theo lịch bảo trì cũng có thể được tạo rồi xóa ngay. Tôi sẽ kiểm tra phiếu thay đổi, lịch sử Task Scheduler và nhật ký tạo tiến trình quanh 09:00 UTC. Nếu không có lịch bảo trì tương ứng, tôi sẽ chuyển hồ sơ cho người phụ trách PC-01 để xác minh.

## Kiểm tra bản xuất

Tôi duyệt cùng hai nhận định rồi xuất báo cáo hai lần. [Bản đủ ba sự kiện](HS-001.md) ghi thời gian tồn tại của T01. Khi [bỏ E3](HS-001-without-E3.md), dòng tạo tác vụ vẫn còn, nhưng câu khẳng định T01 bị xóa sau một giây biến mất vì thiếu bằng chứng.

![Xem trước báo cáo với E1, E2 và E3](../docs/images/report.png)

Chạy `python -m tools.replay_case` để tạo lại hai tệp trong `local/replay/`. [Bài kiểm thử](../tests/test_reports.py) so sánh từng bản với tệp trong thư mục này. Ảnh chụp giao diện ở bước chờ duyệt hồ sơ. Tập lệnh chỉ duyệt nhận định nên giữ trạng thái hồ sơ là **Mới**.

## Mã đối chiếu trong dữ liệu mẫu

- E1 `ev-575eb0926f47b286b4c75938`
- E2 `ev-e6c5c37a7d865c77840a36a0`
- E3 `ev-dabc2dc5f7dd9b5dce1f7d1b`

[Báo cáo dự án bằng tiếng Anh](../REPORT.md) · [Thử nghiệm phát hiện trên log LANL](benchmark.md)
