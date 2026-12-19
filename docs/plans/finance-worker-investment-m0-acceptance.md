# Nghiệm thu M0 và kế hoạch kiểm thử M1 — Finance Worker Investment

**Trạng thái:** M0 NO-GO theo §11.1; M1 chưa được phép bắt đầu. Chưa chạy kiểm thử M1.

**Căn cứ:** [Handoff Finance Worker Investment](finance-worker-investment-handoff.md), đặc biệt §10, §11.1, §11.3 và §11.4; [ADR-0003](../adr/0003-investment-database.md).

**Bằng chứng M0:** [Audit repository](finance-worker-investment-m0-repository.md) và [Kiểm chứng nguồn dữ liệu](finance-worker-investment-m0-sources.md).

## 1. Quyết định gate M0

### Trạng thái hiện tại

**NO-GO — chưa đạt gate dữ liệu §11.1.** Kết quả kiểm chứng và căn cứ nguồn được ghi trong [tài liệu M0 nguồn](finance-worker-investment-m0-sources.md). Kết luận này chỉ mở lại khi có bằng chứng mới đủ điều kiện; không tính dữ liệu ứng viên hoặc dữ liệu mô phỏng là đạt.

| Hạng mục bắt buộc theo §11.1 | Điều kiện GO | Bằng chứng cần ghi nhận | Trạng thái hiện tại |
| --- | --- | --- | --- |
| NAV | Ít nhất 3 quỹ; mỗi quỹ có ≥37 mức NAV tháng liên tiếp; xác định return basis | Nguồn và điều khoản; mã; số kỳ; khoảng thời gian; kỳ thiếu; mẫu dữ liệu thật được phép dùng | **Không đạt:** 0/3 chuỗi vừa xác minh quyền ingest vừa chứng minh ≥37 tháng. DragonCapital có selector DCDS/E1VFVN30/FUEVFVND nhưng mới là ứng viên |
| CPI | Phủ cùng khoảng thời gian với NAV; cùng base hoặc chuỗi MoM đã xác minh | Nguồn, định nghĩa/base, số kỳ, khoảng thời gian, kỳ thiếu, bằng chứng xác minh | **Chưa đạt:** NSO có công bố MoM và bảng niên giám 2020–24; PXWeb chưa chứng minh cửa sổ đồng thời với NAV/benchmark được duyệt |
| Benchmark | Ít nhất một chỉ số phủ cùng khoảng; xác định price index hay TRI | Nguồn và điều khoản; mã chỉ số; cơ sở lợi nhuận; số kỳ/khoảng thời gian/kỳ thiếu | **Chưa đạt:** HOSE xác định cơ sở VN30/VN30TRI/VNAllshare nhưng chưa có chuỗi cùng kỳ và quyền phù hợp |
| Risk-free proxy | Phủ cùng khoảng thời gian; biết quy ước lãi suất | Nguồn và điều khoản; quy ước kỳ hạn, annualization và ngày hiệu lực | **BLOCKED, không phải nguyên nhân NO-GO:** chưa đạt chuỗi/quy ước; chặn Sharpe, alpha, beta và metric dùng proxy. Sortino chỉ BLOCKED nếu MAR dùng proxy mặc định/được chỉ định |
| Tương thích repository | Có mapping code/API/migration/test hiện hữu | Audit repo và baseline | Baseline đã chạy: fmt/lint, 47 test, 1 E2E, Compose config đạt; xem [tài liệu M0 repository](finance-worker-investment-m0-repository.md) |
| IdP và operator | IdP/client cấp scope cần thiết, operator duyệt chuyển M1 | Kiểm tra môi trường/client và phê duyệt | **Chưa xác minh:** IdP còn chờ môi trường; operator chưa duyệt. Đây là gate chuyển bước theo §11.4, tách biệt với NO-GO dữ liệu §11.1 |
| Bỏ qua dữ liệu cục bộ | Xác nhận `/data/` bị git ignore để dữ liệu thật không vào repository | `.gitignore` hiện có mục `/data/` | Đã xác nhận trong repo |

**Quy tắc quyết định:** Theo §11.1, NAV, CPI và benchmark đều là điều kiện dữ liệu bắt buộc; các thiếu hụt hiện tại dẫn đến **NO-GO**. Risk-free không đạt được ghi BLOCKED cho Sharpe, alpha, beta và metric thực sự dùng proxy; Sortino chỉ phụ thuộc proxy khi MAR được cấu hình như vậy. Ngoài gate dữ liệu, trước khi chuyển sang M1 phải đạt gate khởi động riêng theo §11.4: đối chiếu schema với mẫu dữ liệu, IdP cấp scope `investment:*`, operator duyệt. Không thay ngưỡng nếu chưa cập nhật plan.

### Biên bản quyết định

- **Kết luận §11.1:** NO-GO do NAV, CPI và benchmark chưa đạt điều kiện dữ liệu bắt buộc.
- **Căn cứ repo:** Baseline nêu trong [tài liệu M0 repository](finance-worker-investment-m0-repository.md); kiểm tra IdP chưa xác minh.
- **Căn cứ nguồn và quyền sử dụng:** [Tài liệu M0 nguồn](finance-worker-investment-m0-sources.md).
- **Điều kiện còn thiếu:** Ba loại dữ liệu bắt buộc và bằng chứng quyền sử dụng/coverage tương ứng.
- **Gate §11.4 chuyển M1:** Chưa đạt; còn kiểm tra IdP, đối chiếu schema và phê duyệt operator.
- **Ngày ghi nhận:** 2026-12-19.

## 2. Trình tự M1 dự kiến sau gate

M1 bắt đầu chỉ sau GO có bằng chứng, đối chiếu schema với dữ liệu mẫu, xác nhận IdP cấp scope cần thiết và operator duyệt (handoff §11.4). Thực hiện theo thứ tự sau; feature flag của tính năng investment giữ mặc định tắt theo handoff §14.

1. **Chốt hợp đồng dữ liệu nhập:** đối chiếu cột CSV và metadata với NAV, benchmark, CPI, risk-free mẫu đã được phép dùng; chốt ngày định giá, đơn vị, tiền tệ, return basis, thời điểm công bố và quy tắc chuẩn hóa.
2. **Tạo database riêng và migration:** dùng `investment.db`, không chạm `worker.db`; tạo sáu bảng M1 từ §4.2 handoff bằng migration SQL đánh số, `PRAGMA user_version`, bảng `STRICT`, WAL và các pragma được ADR-0003 yêu cầu. Migration phải nguyên tử và có đường rollback rõ ràng; kiểm tra backup và phục hồi trên file tạm trước khi vận hành.
3. **Thực hiện nhập mẫu offline:** script nhận CSV cùng metadata, tính hash artifact, hỗ trợ dry-run không ghi, từ chối toàn bộ lô nếu có lỗi, và nhập có transaction. Dữ liệu thật ở thư mục bị git bỏ qua; fixture kiểm thử là dữ liệu tổng hợp theo §11.3.
4. **Đảm bảo quan sát và truy vấn tái lập:** lưu số thập phân chuẩn hóa dạng `TEXT`, đọc bằng `Decimal`; bảo toàn revision, hash và provenance; tính `as_of` theo ngày công bố nếu có, cùng thời điểm ingestion theo hợp đồng. Cùng file/artifact nhập lại phải replay/idempotent, không tạo quan sát logic trùng.
5. **Thêm truy vấn MCP tối thiểu:** đăng ký `list_instruments` và `get_fund_history` sau feature flag; benchmark có thể chưa có tới M2 nên `list_instruments` phải xử lý `benchmark=null` theo contract. Khi cờ tắt, cả hai tool không được công bố và lời gọi bị từ chối (§8.2). Kiểm tra quyền toàn cục lẫn quyền chính xác theo từng tool; kiểm soát khoảng đọc, kích thước trang, ngày và mã hợp lệ. Duy trì 10 tool tài liệu cũ không đổi schema/hành vi.
6. **Nghiệm thu trước khi mở cờ:** chạy ma trận kiểm thử bên dưới trên DB/file tạm, ghi lệnh, phiên bản, kết quả và artifact; chỉ operator duyệt mới cho phép bật cờ. Không có kết quả kiểm thử M1 trong tài liệu này.

## 3. Phụ thuộc và thao tác operator

| Phụ thuộc / thao tác | Cần có trước hoặc trong M1 | Bằng chứng / đầu ra |
| --- | --- | --- |
| Gate và mẫu dữ liệu | Quyết định GO; các mẫu thật được phép dùng đủ điều kiện §11.1 | Biên bản gate và source registry, không đưa dữ liệu thật/secret vào git |
| Repository và IdP | Mapping package, công cụ MCP, auth và test hiện có; IdP/client có thể biểu diễn `investment:*` | Audit repo; scope được kiểm tra mà không thay OAuth provider |
| Schema | Xác nhận sáu bảng M1 ở §4.2 áp dụng được với dữ liệu mẫu; mapping khác biệt được ghi nhận | Migration và sơ đồ/cột đã đối chiếu; ADR-0003 là quyết định SQLite nền |
| Operator cung cấp | File CSV và metadata đã duyệt; đường dẫn input; mã quỹ/series và quyền lưu artifact; nơi lưu backup thử | Manifest nhập và log dry-run/nhập không chứa dữ liệu nhạy cảm |
| Operator chạy/duyệt | Chạy script offline; chọn thời điểm backup; xác nhận môi trường tạm; quyết định bật feature flag sau nghiệm thu | Log lệnh/kết quả, biên bản duyệt; không mở script nhập qua MCP |
| Vận hành | Cấu hình file database riêng trên ổ cục bộ; quyền truy cập; quy trình backup/restore | Kiểm tra file tạm và runbook phù hợp ADR-0003 |

## 4. Ma trận kiểm thử dự kiến M1

Các ca dưới đây là kế hoạch, không phải kết quả đã chạy. Dùng file SQLite tạm, không `:memory:`, và không dùng dữ liệu thật trong fixture. Nguồn hợp đồng là handoff §10.2, tiêu chí nhập §11.3, điều kiện M1 §11.4 và ADR-0003.

| ID / căn cứ | Setup | Thao tác | Kết quả mong đợi |
| --- | --- | --- | --- |
| DB-01 — §10.2; §4.2; ADR-0003 | File tạm mới; migration SQL đánh số; quan sát `user_version` ban đầu | Chạy migration đến phiên bản M1 | Đúng sáu bảng mục tiêu; schema/constraints/index khớp §4.2; `user_version` đúng; bảng `STRICT`; file DB investment riêng, không đổi worker DB |
| DB-02 — ADR-0003 | Kết nối mới tới file DB tạm | Kiểm tra `journal_mode`, `foreign_keys`, busy timeout; mở hai kết nối | WAL được bật; foreign key và timeout hoạt động trên mọi kết nối theo contract; hành vi ghi tuân `BEGIN IMMEDIATE`, transaction ngắn |
| DB-03 — §10.2; ADR-0003 | DB tạm có foreign key, unique series, alias và dữ liệu tối thiểu | Thử foreign key vi phạm; thử `NULL` ở khóa/unique fields; tạo series/alias trùng hoặc khoảng alias chồng lấn | FK vi phạm bị từ chối; ràng buộc NOT NULL/unique xử lý NULL an toàn; alias không chồng lấn theo quy tắc hợp đồng; không thể ghi trạng thái mồ côi/trùng |
| DB-04 — §9.2; §10.2; ADR-0003 | DB mới và DB đã có migration; snapshot `user_version`/schema trước | Gây lỗi giữa migration trong transaction; kiểm tra schema và version | Migration nguyên tử: hoặc toàn bộ thay đổi được commit, hoặc rollback sạch; không dùng phục hồi backup thay cho tính nguyên tử migration |
| DB-05 — §10.2; ADR-0003 | File DB tạm đang mở theo WAL, có dữ liệu và backup destination tạm | Gọi online backup API; mở bản backup, chạy `PRAGMA integrity_check`; phục hồi sang file tạm đích khác | Backup nhất quán; integrity check trả `ok`; DB phục hồi truy vấn được, đúng phiên bản schema và quan sát; DB nguồn không bị gián đoạn/hư hại |
| CSV-01 — §11.3 | CSV và metadata hợp lệ tổng hợp, gồm nguồn, điều khoản, mã quỹ, unit, currency, return basis, ngày công bố | Chạy `--dry-run`; so sánh hash/log và DB trước-sau | Báo hợp lệ, artifact hash được tính; không tạo bảng/dòng/ghi file dữ liệu vào DB |
| CSV-02 — §11.3 | CSV có một dòng lỗi giữa các dòng hợp lệ | Chạy nhập | Từ chối toàn bộ file, báo số dòng và lý do; không ghi một phần, không tạo provenance/artifact nhập dở |
| CSV-03 — §11.3; §10.2 | CSV/metadata hợp lệ; DB tạm trống | Nhập một lần rồi replay cùng nội dung | Giao dịch nguyên tử; replay idempotent, không có quan sát logic trùng; hash artifact và provenance truy được |
| CSV-04 — §10.2; ADR-0003 | Giá trị thập phân tổng hợp có nhiều chữ số, số 0 đầu phần thập phân và quy mô lớn | Nhập rồi đọc qua repository | Giá trị được chuẩn hóa theo contract dưới dạng TEXT; đọc thành `Decimal` chính xác; không dùng so sánh/sắp thứ tự SQL trên cột Decimal |
| CSV-05 — §4.4; §10.2 | Hai revision tổng hợp của cùng observation; một có thời điểm công bố xác minh được, một không rõ | Nhập và truy vấn `as_of` trước/sau thời điểm công bố; truy vấn revision thiếu thời điểm công bố | Revision bất biến, hash/provenance được giữ; `available_at` lấy từ bằng chứng thời điểm công bố đã xác minh; khi không rõ thì dùng `ingested_at` và đánh dấu độ chắc chắn/availability không rõ; không giả định ngày xuất bản |
| CSV-06 — §11.3 | Metadata thiếu trường bắt buộc hoặc có ngày/đơn vị/return basis không hợp lệ; trường risk-free để trống riêng | Dry-run và thử nhập | Trường bắt buộc sai thì báo lỗi và không ghi. Risk-free là optional; thiếu trường này không chặn seed dữ liệu khác |
| MCP-01 — §10.2; §8.2 | Auth test double/IdP test, cờ tắt | Khám phá/call cả `list_instruments` và `get_fund_history` | Cả hai tool không được công bố; lời gọi trực tiếp bị từ chối; không rò dữ liệu |
| MCP-02 — §10.2 | Cờ bật trong môi trường test; matrix token với global scope `worker` và tool scopes | Kiểm tra dương `worker investment:read`; kiểm tra âm chỉ `worker`, `worker` + sai exact tool scope, và `investment:read` thiếu `worker` | Chỉ token có cả global scope và exact tool scope mới được phép; từng thiếu/sai scope bị từ chối. Áp dụng tương ứng cho `list_instruments` và `get_fund_history` |
| MCP-03 — §10.2 | Registry tool cũ trước thay đổi và test client contract | So sánh đủ schema input/output, annotation/metadata hợp đồng và dispatch của từng tool trước-sau; không chỉ kiểm tra số lượng | Cả 10 tool `worker_health`, `list_destinations`, `import_document`, `import_documents`, `get_task_status`, `get_task_result`, `retry_task`, `cancel_task`, `list_documents`, `get_document_metadata` giữ schema và hành vi tương thích |
| MCP-04 — §10.2 | DB tạm có chuỗi tổng hợp ngắn; cờ bật; scope hợp lệ | Gọi `get_fund_history` với mã, khoảng ngày và giới hạn đọc hợp lệ | Trả đúng chuỗi theo series và `as_of`; response có provenance/revision cần thiết; số dòng và kích thước response nằm trong giới hạn |
| MCP-05 — §10.2 | DB tạm có instruments không benchmark; cờ bật; scope hợp lệ | Gọi `list_instruments` | Trả danh mục hợp lệ; trường benchmark là null; việc gán benchmark thuộc M2 |
| MCP-06 — §10.2 | Cùng DB; các yêu cầu sai tổng hợp | Gọi với mã không tồn tại, ngày đảo/không hợp lệ, giới hạn âm/quá lớn, trang/cursor lỗi, input không hữu hạn nếu trường số áp dụng | Từ chối với lỗi contract ổn định; không query vượt giới hạn, không lộ SQL/path, không sửa dữ liệu |
| MCP-07 — handoff §10.2 | Dataset dài hơn một trang; cursor có `as_of` cố định và fingerprint query | Lấy trang đầu, tạo/thêm revision mới, lấy trang kế tiếp; thử tái dùng cursor với args khác | Các trang cùng một `as_of` và cùng query; đổi args bị từ chối; không lặp hoặc bỏ hàng khi có revision mới giữa các trang. Nếu cursor không thể bảo đảm invariant, pagination chưa đạt nghiệm thu |

## 5. Điều kiện hoàn tất M1

M1 chỉ được đề xuất nghiệm thu khi migration/rollback/restore, nhập mẫu, replay, Decimal, revision/provenance/as_of, giới hạn truy vấn, quyền chính xác theo tool và regression 10 tool cũ đạt; có bằng chứng thực chạy theo §10.2 và §11.3. Mọi test nguồn thật phải được bật rõ trong môi trường có quyền; mặc định dùng fixture tổng hợp. Ghi nhận test thất bại hoặc hạng mục BLOCKED, không diễn giải thành đạt. Sau nghiệm thu M1, có thể tiến tới M2 khi đã chọn một nguồn cho mỗi dataset, biết định dạng, quota và điều khoản theo §11.4.
