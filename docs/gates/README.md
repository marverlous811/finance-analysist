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
| PERF-01 | Downloader dừng tại giới hạn byte. Trình đọc PDF có giới hạn thời gian và CPU, giới hạn bộ nhớ địa chỉ có hiệu lực trên Linux | `tests/test_downloader.py`, `tests/test_https_download.py` |
| RES-01 | Worker đối chiếu ID Drive, tiếp tục từ offset đã xác nhận và giữ PDF tạm giữa các lượt retry. Claim bị gián đoạn tuân thủ giới hạn retry | `tests/test_worker.py`, `tests/test_drive.py` |
| RES-02 | Worker có thể nhập lại file Drive đã mất hoặc chuyển ra khỏi thư mục đích. Phiên upload hết hạn được tạo lại | `tests/test_worker.py`, `tests/test_drive.py` |
| RES-03 | IdP lỗi trả 503. Token không hoạt động trả 401 | `tests/test_auth.py` |
| OPS-01 | Cấu hình Compose hợp lệ và SQLite có quy trình sao lưu/khôi phục | `docker compose --env-file .env.example config --quiet`, hướng dẫn quản trị |
| SEC-03 | Egress cho DNS TCP và UDP tới đúng resolver IPv4 trước khi chặn dải riêng | Kiểm tra luật kernel trong network namespace Linux vì cần iptables |
| OPS-02 | Client thực hoàn tất OAuth qua HTTPS, chạy import, kiểm tra duplicate và khôi phục trên Drive | **Chờ môi trường** |

Cổng OPS-02 yêu cầu domain HTTPS, OAuth IdP đã đăng ký client và thư mục
Drive chỉ dùng cho kiểm thử. Dữ liệu giả lập dùng để kiểm tra code trước
khi nghiệm thu trực tiếp.

Các tiêu chí trong tài liệu này và lệnh `make check-gates` hiện áp dụng cho
baseline Document Worker. Nghiệm thu milestone đầu tư theo handoff Finance
Worker được theo dõi riêng tại [kế hoạch nghiệm thu M0/M1](../plans/finance-worker-investment-m0-acceptance.md).
