# Kiến trúc Document Worker

```text
Trợ lý MCP
  |
  | HTTPS + OAuth
  v
Nginx
  |
  | Streamable HTTP
  v
FastMCP --> Worker --> SQLite (tác vụ, audit, metadata)
              |
              +--> HTTPS (nguồn PDF đã duyệt)
              +--> Tiến trình kiểm tra PDF
              +--> Google Drive API
```

Worker lấy quyền thao tác từ hai hệ thống độc lập. Nhà cung cấp OAuth xác
thực client MCP và chủ thể. OAuth của Google cấp quyền vào các thư mục Drive
mà quản trị viên cấu hình. Mỗi công cụ tác vụ chỉ thao tác trên tác vụ thuộc
client và chủ thể hiện tại. Quyền đọc metadata tài liệu theo thư mục đích.

Sau khi tải PDF, Worker lưu dấu kiểm tra tài liệu và ID Drive đã dự trữ trước
khi tải lên. Nếu upload đã thành công khi Worker bị gián đoạn, lần chạy lại
đối chiếu ID và metadata với Drive trước khi gửi dữ liệu. SQLite lưu thời
điểm retry cho từng mục và giữ kết quả các mục đã hoàn tất.

Xem [giao diện và lưu trữ](techs/document-worker.md),
[quyết định kiến trúc](adr/0001-document-worker.md),
[kế hoạch triển khai](plans/document-worker-handoff.md) và
[hướng dẫn quản trị](operations/document-worker.md).
