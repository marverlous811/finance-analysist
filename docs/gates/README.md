# Tiêu chí nghiệm thu Document Worker

`make check-gates` chạy bộ kiểm thử tự động và kiểm tra cấu hình Docker
Compose. `make e2e` chạy luồng MCP cục bộ với IdP và Drive giả lập. Nghiệm thu
triển khai cần thực hiện các hàng đánh dấu **Chờ môi trường** trên thư mục
Drive thử nghiệm theo [hướng dẫn quản trị](../operations/document-worker.md).

| ID | Tiêu chí | Kiểm tra |
| --- | --- | --- |
| UC-01 | Client được cấp quyền có thể gửi tác vụ và nhận metadata Drive sau khi xác minh | `tests/test_mcp_worker.py`, `tests/test_drive.py` |
| UC-02 | Tác vụ batch giữ kết quả từng tài liệu và xử lý lại đúng mục lỗi | `tests/test_worker.py` |
| SEC-01 | Worker từ chối URL ngoài allowlist, địa chỉ DNS ngoài phạm vi, nguồn chuyển hướng trái phép và token sai audience | `tests/test_downloader.py`, `tests/test_mcp_health.py`, `tests/test_mcp_worker.py` |
| SEC-02 | Client và chủ thể bị giới hạn theo tài nguyên được cấp quyền | `tests/test_worker.py`, `tests/test_mcp_worker.py` |
| PERF-01 | Downloader dừng tại giới hạn byte, xử lý theo luồng và dùng tiến trình giới hạn tài nguyên để đọc PDF | `tests/test_downloader.py` |
| RES-01 | Upload có kết quả chưa rõ được đối chiếu bằng ID Drive đã lưu. Khởi động lại giữ được tác vụ | `tests/test_worker.py`, `tests/test_drive.py` |
| OPS-01 | Cấu hình Compose hợp lệ và SQLite có quy trình sao lưu/khôi phục | `docker compose --env-file .env.example config --quiet`, hướng dẫn quản trị |
| OPS-02 | Client thực hoàn tất OAuth qua HTTPS, chạy import, kiểm tra duplicate và khôi phục trên Drive | **Chờ môi trường** |

Cổng OPS-02 yêu cầu domain HTTPS, OAuth IdP đã đăng ký client và thư mục
Drive chỉ dùng cho kiểm thử. Dữ liệu giả lập dùng để kiểm tra code trước
khi nghiệm thu trực tiếp.
