# Giao diện và lưu trữ Document Worker

Các lựa chọn vận hành dựa trên [ADR-0001](../adr/0001-document-worker.md).
Cấu hình môi trường và quyền Google Drive được mô tả trong
[hướng dẫn quản trị](../operations/document-worker.md).

## Công cụ MCP

| Công cụ | Kết quả |
| --- | --- |
| `worker_health` | Phiên bản, readiness và danh sách công cụ |
| `list_destinations` | Alias đích được cấp quyền |
| `import_document`, `import_documents` | ID tác vụ của một PDF hoặc batch tối đa 50 PDF |
| `get_task_status` | Trạng thái, số mục theo trạng thái, thời điểm retry |
| `get_task_result` | Kết quả Drive hoặc mã lỗi theo mục |
| `retry_task`, `cancel_task` | Trạng thái sau khi yêu cầu thử lại hoặc hủy |
| `list_documents`, `get_document_metadata` | Metadata tài liệu theo quyền của client |

`import_document` nhận trường `request`. `import_documents` nhận mảng
`requests`. Mỗi mục chứa `source_url`, `filename`, `destination` và có thể
thêm `metadata`, `idempotency_key`. Giữ nguyên thứ tự và payload khi gửi lại
batch có idempotency key. `list_documents` hỗ trợ `ticker`, `year`, `period`,
`document_type`, `destination`, `limit` và `offset`.

Lỗi cấp công cụ trả về `error` với `code`, `message` và `retryable`.
`get_task_result` trả lỗi theo từng mục. Kết quả nhập trùng trả lại ID tài
liệu và tham chiếu Drive đã xác minh cùng cờ `duplicate`.
Danh sách và metadata tài liệu lấy alias hiện tại theo ID thư mục. Khi quản
trị viên đổi alias mà giữ nguyên thư mục, client được cấp quyền vào alias mới
vẫn đọc được tài liệu cũ.

## Trạng thái và phục hồi

```text
QUEUED --> RUNNING --> SUCCEEDED / PARTIALLY_SUCCEEDED / FAILED
              |
              +--> RETRY_WAIT --> RUNNING
              |
              +--> CANCELLED
```

SQLite giữ quyền sở hữu, trạng thái và mốc retry riêng cho mỗi mục. Khi
khởi động lại, lượt bị gián đoạn được tính vào giới hạn retry. Worker giữ
kết quả đã xác minh nếu có yêu cầu hủy giữa lúc upload. Nếu lượt đang chạy
gặp lỗi sau yêu cầu hủy, mục chuyển sang `CANCELLED`.

Các lỗi `TASK_INTERRUPTED`, `PDF_RESOURCE_LIMIT` và lỗi I/O tạm thời
`LOCAL_STORAGE_UNAVAILABLE` có thể thử lại theo giới hạn.

Nội dung được định danh bằng SHA-256 và ID thư mục đích. Worker ghi SHA-256,
kích thước, số trang và ID Drive dự trữ vào SQLite trước upload. Sau gián
đoạn, Worker tra ID đã ghi rồi đối chiếu kích thước và checksum từ Drive.
Nếu Drive còn giữ phiên upload, Worker đọc offset Drive đã xác nhận và dùng
lại PDF đã kiểm tra trong thư mục tạm. Mặc định mỗi chunk có tối đa 120 giây
và mỗi lượt upload có tối đa 20 phút. Phiên hết hạn được thay thế với cùng ID
đã dự trữ. URI phiên nằm trong SQLite và cần được bảo vệ cùng bản sao lưu.
Nếu dùng bản sao SQLite cũ hơn thao tác upload, Worker tra dấu nhập trong
`appProperties` của Drive trước khi tạo tệp.

Khi tham chiếu đã đăng ký trả 404, nằm trong thùng rác hoặc chuyển ra khỏi thư
mục đích, Worker xác minh lại quyền ghi và tra dấu nhập trong thư mục trước
khi thay thế tham chiếu cũ. Kết quả tác vụ trước đó có thể mất liên kết Drive
đã lỗi thời.

- [Tra cứu appProperties trên Drive](https://developers.google.com/workspace/drive/api/guides/search-files)
- [Tải tệp lên Drive theo phiên](https://developers.google.com/workspace/drive/api/guides/manage-uploads)
