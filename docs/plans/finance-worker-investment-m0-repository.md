# M0 — Kiểm kê repository và baseline

**Ngày kiểm tra:** 19/12/2026

**Nhánh:** `docs/investment-m0-audit`
**Phạm vi:** kiểm kê mã nguồn, hợp đồng MCP, kiểm thử cục bộ và cấu hình triển khai trong repository. Không gọi IdP hoặc Drive production, không truy cập dữ liệu thị trường bên ngoài.

## Kết quả baseline

| Lệnh | Kết quả |
| --- | --- |
| `make fmt` | Đạt; Ruff import/format và Markdown đều hoàn tất, 21 Python file không đổi. |
| `make lint` | Đạt; Python, shell, Markdown không có lỗi. |
| `make test` | Đạt: 47 passed trong 3,64 giây (Python 3.12, `uv --locked`). |
| `make e2e` | Đạt: 1 passed trong 0,69 giây (`tests/test_mcp_worker.py`). |
| `make check-gates` | Đạt: 47 passed trong 3,25 giây; `docker compose --env-file .env.example config --quiet` thành công. |

`make fmt` không tạo thay đổi ngoài tài liệu M0 này. Baseline không bổ sung test code. Coverage yêu cầu nhưng chưa có trong repo: test contract âm theo từng tool cho scope tài chính, retry/cancel/duplicate qua MCP, và test khôi phục backup investment DB (vì module đó chưa tồn tại).

## Hiện trạng so với M1

| Hạng mục mục tiêu M1 | Hiện trạng repository | Đánh giá |
| --- | --- | --- |
| Giữ 10 capability MCP hiện có | `src/document_worker/` có server FastMCP, service, repository, migrations 001–002; tổng cộng 10 tool: `worker_health` và 9 tool tài liệu. | Có nền tảng cần bảo toàn. |
| DB riêng `investment.db`, SQLite/migrations | Chỉ cấu hình `database_path` mặc định `/data/worker.db`; migrations thuộc schema tài liệu. Không có package đầu tư, DB hoặc migration đầu tư. | Chưa bắt đầu. |
| Sáu bảng M1, nguồn/chứng cứ và import CSV có dry-run | Không thấy schema, source registry, importer hay dữ liệu mẫu đầu tư. | Chưa bắt đầu; không có căn cứ xác nhận dữ liệu thị trường. |
| `list_instruments`, `get_fund_history` và quyền `investment:*` | Không có tool hoặc scope đầu tư. Auth yêu cầu scope chung `worker`; không có ánh xạ scope theo tool. | Chưa đáp ứng; cần thiết kế/kiểm thử ở M1 mà không thay provider. |
| Quyền sở hữu task, retry/cancel, Drive compatibility | Có owner gắn với client và subject, task bền vững SQLite, retry/cancel hợp tác, Drive resumable upload. | Có kiểm thử hồi quy nền cho luồng tài liệu; giữ nguyên hợp đồng này. |

`src/main.py` hiện chỉ là placeholder; image Docker chạy `python -m document_worker` và chỉ COPY package `document_worker`. Vì thế package tài liệu là dịch vụ thực thi hiện tại; `main.py` không phải entrypoint để mở rộng.

## Ràng buộc ADR đã chấp nhận

- [ADR-0001](../adr/0001-document-worker.md): Python 3.12 runtime; MCP SDK v1 OAuth resource server; introspection phải có audience, expiry, scope, client ID, subject; dùng Drive `drive.file` mặc định và nghiệm thu môi trường thật riêng.
- [ADR-0002](../adr/0002-drive-scope.md): chỉ cấu hình `drive` khi operator chọn rõ và grant tương ứng khớp; giữ giới hạn thư mục và quyền client.
- [ADR-0003](../adr/0003-investment-database.md): investment DB riêng `/data/investment.db`, SQLite `sqlite3`, migration đánh số theo `user_version`, WAL/foreign keys/busy timeout/`BEGIN IMMEDIATE`; decimal lưu TEXT đọc bằng `Decimal`; ngày ISO và thời gian UTC RFC 3339 cố định. Không thêm ORM/Alembic hoặc dùng chung `worker.db`.

Không sửa code hay ADR trong M0. Plan đầu tư là mục tiêu, các quyết định đã accepted ở ADR là ràng buộc triển khai.

## Hợp đồng 10 tool MCP hiện có

Nguồn chữ ký/schema là `src/document_worker/tools.py`, `server.py` và `models.py`; tổng số là 10 capability như handoff nêu: một health và chín tool tài liệu. Các tool được khai báo structured output; schema response không giới hạn chặt hơn object tổng quát. Lỗi nghiệp vụ do `_invoke` trả object `{"error":{"code":"...","message":"...","retryable":bool}}`; lỗi infrastructure ngoài dự kiến được làm sạch thành `INTERNAL_ERROR`. Đây là response của tool, không phải lỗi HTTP/SDK.

Schema dùng chung `DocumentImportRequest` (extra bị cấm): `source_url: string` (1–8192 ký tự), `filename: string` (1–255; basename an toàn, NFC, kết thúc `.pdf`), `destination: string` (1–100), `metadata: DocumentMetadata` (optional trong JSON Schema; nếu thiếu lúc runtime tạo `DocumentMetadata()` với các thuộc tính null), `idempotency_key: string|null` (optional/null, nếu có dài 1–200). Metadata (extra bị cấm): `ticker: string|null` tối đa 30; `year: integer|null` 1900–3000; `period: string|null` tối đa 30; `document_type: string|null` tối đa 80. Batch là mảng 1–50 request; server cũng giới hạn theo `max_batch_size` (tối đa 50).

| Tool và chữ ký Python | Đầu vào/schema | Kết quả logic |
| --- | --- | --- |
| `worker_health()` — đăng ký tại `server.py` | Không có tham số | `{version: string, ready: bool, capabilities: string[]}` |
| `list_destinations()` | Không có tham số | `{destinations: string[]}` theo client đã xác thực |
| `import_document(request: ImportInput)` | Một `DocumentImportRequest` | `{task_id: string}`; enqueue tác vụ đơn |
| `import_documents(requests: BatchInput)` | Mảng 1–50 `DocumentImportRequest` | `{task_id: string}`; enqueue batch |
| `get_task_status(task_id: str)` | `task_id: string` | Trạng thái và tiến độ aggregate của task do caller gửi |
| `get_task_result(task_id: str)` | `task_id: string` | Kết quả theo từng tài liệu của task do caller gửi |
| `retry_task(task_id: str)` | `task_id: string` | Retry các item lỗi đủ điều kiện trong task của caller |
| `cancel_task(task_id: str)` | `task_id: string` | Yêu cầu hủy hợp tác task của caller |
| `list_documents(ticker: str\|None=None, year: int\|None=None, period: str\|None=None, document_type: str\|None=None, destination: str\|None=None, limit: int=50, offset: int=0)` | Bộ lọc tùy chọn; `limit` 1–100, `offset` 0–1.000.000 | Danh sách tài liệu caller được xem, có phân trang |
| `get_document_metadata(document_id: str)` | `document_id: string` | Metadata tài liệu caller được xem |

Các tool task lấy principal từ OAuth access token, cần có `client_id` và `subject`; owner được ghép từ hai giá trị. Không tìm thấy ID không đồng nghĩa được truy cập: repository giới hạn thao tác theo owner. `worker_health` không nằm trong `register_tools` và được MCP SDK expose riêng.

## OAuth, task và Drive: bằng chứng hồi quy

- **OAuth cục bộ:** `IntrospectionVerifier` kiểm tra token active, client thuộc allowlist, subject không rỗng, expiry còn hạn, audience chứa đúng resource URL, issuer khớp cấu hình và scope là chuỗi. Nếu claim `iss` bị thiếu, verifier dùng issuer đã cấu hình; test hiện có chấp nhận trường hợp thiếu claim này. `AuthSettings` đặt `required_scopes=[settings.required_scope]` toàn server (mặc định `worker`), không phải kiểm tra scope `investment:*` theo tool. `tests/test_auth.py` dùng HTTPX MockTransport để bao phủ sai audience, issuer sai kiểu, inactive, client lạ, hết hạn, subject rỗng; test IdP giả lập unavailable thành 503 đã làm sạch và token inactive thành 401.
- **Task/ownership:** `tests/test_worker.py` có kiểm thử partial batch và dedupe có phạm vi, hủy task đang chờ, retry lỗi tạm thời, giới hạn interrupted attempts, khôi phục/resume sau restart và quyền tài liệu theo alias. `tests/test_mcp_worker.py` qua MCP với verifier giả và FakeDrive kiểm `list_tools()` có 10 tool, schema input `import_document.request` là object, audience sai bị 401, input lỗi được làm sạch, import/status/result/list_documents hoạt động và subject khác bị từ chối với `TASK_NOT_FOUND`. Đây không phải E2E introspection hoặc Drive thật; không có retry/cancel/duplicate qua MCP hay matrix scope từng tool. Contract đầu tư cần bổ sung ở M1.
- **Drive:** `tests/test_drive.py` kiểm tra scope grant khớp cấu hình, upload/verification, phục hồi bằng app properties sau restore DB, resume từ offset xác nhận và tạo lại session hết hạn. Worker tests kiểm tra resume upload mơ hồ và thay thế tham chiếu Drive stale. Toàn bộ gọi HTTP Drive dùng transport giả lập; không phải bằng chứng grant/token hoặc ghi Drive thật.

**Ranh giới xác minh:** đây là kiểm chứng code và test local với token/IdP/Drive giả. Không có quyền hoặc thông tin kết nối IdP production, không thực hiện introspection thật, không xác nhận Keycloak issuer/audience/scope/client registration, không xác nhận client ChatGPT, grant Drive, alias/folder hay upload production. Theo yêu cầu handoff, các mục đó cần operator cấp môi trường/quyền và nghiệm thu riêng; trạng thái hiện tại là **chưa xác minh**, không suy diễn thành đạt.

## Nguồn dữ liệu và quyết định go/no-go

Trong repository không có file mẫu thị trường. Kiểm tra này không bao gồm workspace/Drive, hoặc dữ liệu do operator cung cấp ngoài repository, và không đưa ra kết luận go/no-go theo §11.1. Không tải dữ liệu hay dựng dữ liệu tổng hợp để giả là dữ liệu thật. Phạm vi xác minh nguồn và quyền sử dụng được ghi trong [tài liệu M0 về nguồn dữ liệu](finance-worker-investment-m0-sources.md).

## Mapping bước tiếp theo

1. Giữ server, 10 tool và semantics OAuth/task/Drive hiện tại; bổ sung M1 sau khi go/no-go dữ liệu và IdP scope được operator xác nhận.
2. Tạo package investment và repository riêng cùng migrations theo ADR-0003; không sửa migration/tables tài liệu.
3. Thêm contract test cho tool tài chính và scope `investment:*`, negative tests owner/client/subject, migration/idempotent import/backup; bảo đảm fixture Drive CI vẫn giả lập.
4. Chỉ kiểm tra IdP/Drive thật trong môi trường được ủy quyền; không thay issuer hay deployment trong M0.
