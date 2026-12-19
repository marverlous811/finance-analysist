# Finance Worker: nền tảng dữ liệu đầu tư

## Bàn giao triển khai cho coding agent

**Phiên bản:** 1.0 — 19/12/2026  
**Trạng thái:** Đề xuất triển khai; chưa phải mô tả hệ thống đã triển khai  
**Ngôn ngữ:** Tiếng Việt; identifier, API contract và coding conventions bằng tiếng Anh  
**Phạm vi:** Mở rộng Finance Worker hiện có thành nền tảng dữ liệu tài chính phục vụ nghiên cứu đầu tư Việt Nam.

---

## 0. Yêu cầu dành cho coding agent

1. Đọc toàn bộ tài liệu và `AGENTS.md` trong repository trước khi sửa code. Kiểm tra cấu trúc, dependency lock, migration, test, authentication, task runner và cách đăng ký MCP tool hiện có.
2. Lập mapping giữa thiết kế này và code thực tế. Không tạo lại server, không phá vỡ API cũ, không tự thay đổi OAuth provider, deployment hoặc xóa dữ liệu cũ.
3. Thực hiện lần lượt milestone M0–M7; mỗi milestone có PR/commit, migration, tests, hướng dẫn vận hành và bằng chứng nghiệm thu riêng. Chỉ chuyển milestone khi các tiêu chí đạt.
4. Các bảng, công thức, tên tool trong tài liệu là **hợp đồng mục tiêu**. Nếu code hiện có khác, tạo adapter hoặc migration có kiểm thử; ghi ADR cho thay đổi có ảnh hưởng đến API.
5. Không giả lập dữ liệu thị trường rồi báo thành dữ liệu thật; không tự suy ra API upstream, không dùng thông tin chưa kiểm định. Mọi thiếu dữ liệu phải có trạng thái, lý do và nguồn.
6. Không thực thi giao dịch, chuyển tiền, ra lệnh mua bán hoặc tự điều chỉnh danh mục. Worker chỉ thu thập, tính toán, truy vấn và xuất kết quả. AI phân tích; người dùng quyết định.

### 0.1 Bối cảnh và hệ thống kế thừa

- Deployment mục tiêu: Ubuntu, Docker Compose, Python 3.12, FastMCP/Streamable HTTP, Uvicorn, Nginx.
- Endpoint MCP: `https://worker.example.com/mcp` (placeholder). Địa chỉ production do operator cấu hình khi triển khai, không ghi vào repository. Không hard-code endpoint trong business logic.
- OAuth 2.0; định hướng dùng Keycloak do người dùng chọn. Kiểm tra issuer, audience, scope và cách xác thực đang sử dụng trong repository; không giả định cấu hình production đã hoàn tất.
- Quan sát qua MCP ngày 19/12/2026: worker version `0.1.0`, `ready=true`; công bố 10 capabilities: `worker_health`, `list_destinations`, `import_document`, `import_documents`, `get_task_status`, `get_task_result`, `retry_task`, `cancel_task`, `list_documents`, `get_document_metadata`.
- Handoff trước đây cho Document Worker dùng SQLite WAL, destination alias, PDF validation, hash, idempotency, batch task, Drive upload. Phiên bản này mở rộng phạm vi, **không ghi đè yêu cầu của module PDF**.
- Nghiên cứu hiện có trên Drive: 62 quỹ cổ phiếu/ETF; 36 có dữ liệu lợi nhuận ít nhất một năm 2021–2025, 19 đủ 5 năm, 34 có MDD báo cáo trên lịch sử không đồng nhất. Đây là snapshot nghiên cứu, không phải sổ đăng ký thị trường chính thức; không cố định số quỹ bằng 62.
- Workspace nghiên cứu nằm trên Drive; operator cung cấp link ngoài repository. Destination `etf_research` do người dùng cấu hình; xác minh alias tồn tại lúc triển khai, không mở quyền ghi Drive rộng hơn.
- Bảng thẩm định quỹ bước 4/6 và báo cáo bước 6 cũng do operator cung cấp ngoài repository. Seed metadata qua bản xuất được người dùng cho phép, không phụ thuộc trực tiếp vào file thủ công lúc runtime.

## 1. Yêu cầu nghiệp vụ

### 1.1 Mục tiêu

- Xây dựng kho lịch sử tài chính có cấu trúc, truy vấn được từ MCP, có provenance, tái lập được, ưu tiên quỹ Việt Nam và chỉ số tham chiếu.
- So sánh hiệu suất và rủi ro trên cùng khoảng thời gian, cùng tiền tệ, cùng cơ sở lợi nhuận.
- Tính lợi nhuận thực sau CPI chính thức hoặc CPI rổ chi tiêu cá nhân (tùy chọn tương lai) và chi phí cơ hội của tài sản phòng thủ.
- Đánh giá độ tập trung danh mục: top holdings, ngành, issuer group (bao gồm nhóm Vingroup), trùng lặp quỹ và thanh khoản.
- Backtest danh mục giả định, góp vốn định kỳ, tái cân bằng và stress test; không dùng dữ liệu tương lai.
- Cho phép AI lấy dữ liệu theo yêu cầu, tổng hợp nguồn và phát hiện thiếu dữ liệu; không bắt buộc LLM trong worker.

### 1.2 Người dùng và use case

| Người dùng | Use case                                | Kết quả                                        |
| ---------- | --------------------------------------- | ---------------------------------------------- |
| Nhà đầu tư | Xem NAV, benchmark, CPI, vàng, tiền gửi | Chuỗi thời gian kèm nguồn gốc                  |
| AI analyst | So sánh 5–20 quỹ trên cùng kỳ           | Metric, điều kiện so sánh và dữ liệu còn thiếu |
| AI analyst | Kiểm tra sức mua thực và drawdown       | Lợi nhuận thực, MDD, thời gian phục hồi        |
| AI analyst | Phân tích tập trung/trùng lặp           | Tỷ trọng look-through, độ phủ                  |
| AI analyst | So sánh kịch bản danh mục               | Backtest theo giả định hiện tại và stress test |
| Operator   | Đồng bộ, retry, kiểm tra nguồn          | Trạng thái tác vụ, báo cáo chất lượng, log     |

### 1.3 Phạm vi

**MVP:** catalog instruments, fund NAV, benchmark, CPI tháng, risk-free proxy; chuẩn hóa, SQLite, source adapter, incremental sync, tính metrics, MCP read/write có phân quyền, test và monitoring tối thiểu (§9.4). Mỗi dataset chỉ dùng một nguồn trong MVP.

**Sau MVP:** giá ETF, vàng, lãi suất tiết kiệm, quỹ trái phiếu, macro mở rộng, holdings, events, backtest, reports đến Drive, scheduler.

**Ngoài phạm vi:** giao dịch tự động, tư vấn được cá nhân hóa tự động, truy cập tài khoản chứng khoán/ngân hàng, lưu credential khách hàng ngoài phạm vi, crawler toàn internet, dữ liệu trả phí chưa được cấp quyền, AI tự động tạo chiến lược rồi giao dịch, thay thế hệ thống tài liệu.

## 2. Kiến trúc

```text
Mức 1: hệ thống

ChatGPT / MCP client
  |
  | HTTPS + OAuth
  v
Nginx --> FastMCP API
            |
            +--> Document service (hiện có) --> worker.db, Google Drive
            +--> Read service ----------------> investment.db
            +--> Analytics service -----------> investment.db
            +--> Job service --- tạo job -----> investment.db

Mức 2: job runner

Scheduler --- tạo job theo lịch --> investment.db
                                      |
                                      | claim
                                      v
                               Durable job runner
                                      |
                                      v
                               Provider adapters <-- HTTPS -- nguồn đã duyệt
                                      |
                                      v
                             Chuẩn hóa + kiểm tra chất lượng
                                      |
                                      | observation + checkpoint
                                      v
                                investment.db
```

API, job runner và `investment.db` đều được giám sát theo §9.4.

### 2.1 Quyết định thiết kế

| ADR    | Quyết định                                                                                | Lý do                                                                       |
| ------ | ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| ADR-01 | Modular monolith, API và runner tách tiến trình                                           | Nhỏ, dễ vận hành; tránh phân tán sớm                                        |
| ADR-02 | SQLite file riêng cho financial data, theo [ADR-0003](../adr/0003-investment-database.md) | Dưới 1 triệu dòng, một máy, ghi theo đợt; không ảnh hưởng database tài liệu |
| ADR-03 | Job bất đồng bộ, bền vững trong `investment.db`                                           | Retry và restart an toàn; chưa cần Redis/Celery                             |
| ADR-04 | Adapter theo nguồn, schema chuẩn chung                                                    | Thay nguồn không ảnh hưởng consumer                                         |
| ADR-05 | Quan sát bất biến có version, truy vấn point-in-time                                      | Kiểm toán, tránh look-ahead và sửa số liệu lịch sử im lặng                  |
| ADR-06 | Đọc đồng bộ có giới hạn; sync/backtest lớn chạy bất đồng bộ                               | Giới hạn latency MCP, giảm timeout                                          |
| ADR-07 | Phép tính tất định, phương pháp có version                                                | Tái lập, kiểm thử, AI nhận kết quả thay vì tự đoán                          |
| ADR-08 | VND là tiền tệ chuẩn nhưng không ép quy đổi                                               | Giữ currency gốc; FX cần nguồn cùng kỳ                                      |
| ADR-09 | Timestamp theo UTC, ngày định giá theo Asia/Ho_Chi_Minh                                   | Không lệch ngày giao dịch                                                   |

### 2.2 Công nghệ đề xuất

Python 3.12, FastMCP hiện có, Pydantic, `sqlite3` của Python với migration SQL đánh số ([ADR-0003](../adr/0003-investment-database.md)), HTTPX, NumPy/Pandas, SciPy/Statsmodels khi cần, Pytest, structured JSON logging, Prometheus/Grafana, Docker Compose. Chọn phiên bản thực tế tương thích repository và pin lockfile; không tự nâng major version.

### 2.3 Cấu trúc module gợi ý (điều chỉnh theo repo)

```text
src/finance_worker/
  mcp/                    # adapter cho tool, ngữ cảnh xác thực, định dạng response
  document/               # module hiện có, giữ nguyên hành vi
  investment/
    domain/               # entity, money/observation, enum, exception
    application/          # command, query, use case
    ports/                # interface cho provider, repository, job
    infrastructure/
      persistence/        # repository sqlite3, migration SQL đánh số
      providers/          # một adapter cho mỗi nguồn được duyệt
    normalization/        # ánh xạ ngày, đơn vị, tiền tệ, chuỗi
    quality/              # kiểm tra, cách ly, đối chiếu
    analytics/            # hàm thuần, tất định
    backtest/             # mô phỏng theo sự kiện và kịch bản
    jobs/                 # máy trạng thái, scheduler, lease, retry
    exports/              # xuất báo cáo có giới hạn, dùng lại Drive adapter
  settings/
tests/
  unit/
  integration/
  contract/
  fixtures/
docs/
```

**Quy tắc phụ thuộc:** MCP → application → domain/ports; infrastructure hiện thực các port. Analytics không truy cập HTTP/DB; nhận dataset đã chuẩn hóa. Job manager không tự ra quyết định đầu tư. Tác vụ tính toán hoặc IO chặn không được làm nghẽn event loop; dùng worker process hoặc executor có giới hạn.

## 3. Nguồn dữ liệu

### 3.1 Danh mục nguồn ứng viên

Chưa xác nhận API, license, historical coverage, quota hay endpoint cụ thể. Các URL dưới đây là đầu mối khảo sát, không phải cam kết quyền truy cập. M0 phải xác minh điều khoản, dữ liệu mẫu, quyền sử dụng, tần suất và độ chính xác trước khi bật adapter.

| Dataset                                 | Nguồn chính dự kiến                                                | Nguồn phụ / đối chiếu                    | Tần suất mục tiêu        |
| --------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------- | ------------------------ |
| Danh mục công cụ / quỹ                  | SSC, HOSE/HNX, công ty quản lý quỹ                                 | Fmarket, báo cáo thị trường              | Khi thay đổi             |
| NAV/CCQ, số CCQ, AUM của quỹ            | Công bố, factsheet, lịch sử NAV chính thức của công ty quản lý quỹ | Fmarket hoặc nguồn được phép             | Mỗi ngày định giá        |
| NAV ETF, benchmark tương ứng            | Công ty quản lý quỹ và công bố chính thức của sở giao dịch         | Báo cáo quỹ                              | Mỗi ngày định giá        |
| OHLCV, spread của ETF                   | Sở giao dịch hoặc nguồn thị trường có giấy phép                    | Nguồn được phép                          | Hằng ngày, spread nếu có |
| Benchmark price / TRI                   | Đơn vị cung cấp chỉ số, sở giao dịch                               | Nhà cung cấp dữ liệu có giấy phép        | Hằng ngày                |
| CPI chung, lõi, theo nhóm               | Cơ quan thống kê quốc gia: <https://www.nso.gov.vn/>               | Báo cáo chính thức                       | Hằng tháng               |
| GDP, FDI, bán lẻ, thu nhập, đầu tư công | NSO, cơ quan phụ trách đầu tư/ngân sách                            | Ấn phẩm chính thức                       | Hằng tháng/quý           |
| Tín dụng, M2, lãi suất điều hành, FX    | SBV: <https://www.sbv.gov.vn/>                                     | Bản tin thống kê chính thức              | Hằng ngày/tháng          |
| Lợi suất trái phiếu chính phủ           | HNX, nguồn chính thức hoặc nguồn lợi suất có giấy phép             | Bản tin chính thức                       | Hằng ngày/tháng          |
| Lãi suất tiền gửi                       | Biểu lãi suất chính thức của ngân hàng; kỳ hạn và điều kiện        | Bảng so sánh đã công bố và được xác minh | Khi thay đổi             |
| Vàng (SJC, nhẫn)                        | Báo giá chính thức của đơn vị kinh doanh; giá mua/bán, sản phẩm    | Chỉ số vàng chính thức (khác giá bán lẻ) | Hằng ngày                |
| Holdings / factsheet                    | Báo cáo tháng/quý chính thức của công ty quản lý quỹ               | Danh mục tài liệu trên Drive             | Hằng tháng/quý           |
| Phân phối / sự kiện doanh nghiệp        | Thông báo của công ty quản lý quỹ/sở giao dịch                     | Công bố chính thức                       | Khi có sự kiện           |

Trang tham khảo để khảo sát: <https://www.hsx.vn/> ; <https://www.hnx.vn/> ; <https://www.ssc.gov.vn/> ; <https://fmarket.vn/>. Không mặc định các URL này cho phép tải dữ liệu lịch sử.

### 3.2 Độ phủ mục tiêu và tiếp nhận nguồn

- NAV/price/benchmark: target 2016-01-01 đến hiện tại hoặc từ inception; tối thiểu 36 monthly returns cho risk ratios, ưu tiên 60–120.
- CPI tháng: target cùng kỳ, gồm `index_level` và `base_period` hoặc month-over-month published rate. Không ghép các chỉ số có base khác nếu chưa rebasing.
- Cần phân biệt NAV/CCQ, NAV total, market close, price index, total-return index; giữ nguyên đơn vị nguồn.
- Chọn first wave: MBVF, VCBF-BCF, DCDS, VEOF, VESAF, SSISCA, BVFED, FUEVN100, E1VFVN30, FUEVFVND, FUESSVFL. TCBF là quỹ trái phiếu, chuyển sang M4 và không đếm vào 62 quỹ cổ phiếu/ETF. Catalog mở rộng đến 62 và các quỹ mới.
- Trong MVP, operator chọn một nguồn cho mỗi dataset từ kết quả M0. Nguồn phụ chỉ dùng để đối chiếu thủ công. Đổi nguồn tạo `series` mới; không tự nối hai chuỗi.
- Với mỗi nguồn, ghi `provider_id`, URL nguồn, điều khoản/quyền, dataset list, timezone, publication schedule, sample size, mapping, unit, return basis, authentication method, data gaps, quota, attribution, provenance.
- Nếu nguồn chỉ cung cấp annual returns, lưu series annual riêng; **không nội suy thành NAV tháng/ngày**.
- Nếu chỉ có PDF, giữ bản gốc/hash/Drive document ID và bảng trích với page/table/cell locator. OCR/trích PDF là module tùy chọn; dữ liệu chưa kiểm chứng ở staging/quarantine.
- Công bố coverage theo từng mã/dataset, expected dates và actual dates. Không đảm bảo 62/62 nếu nguồn không được phép hoặc không đủ lịch sử.

### 3.3 Hợp đồng provider

```python
class Provider(Protocol):
    async def discover(self, dataset: str, cursor: str | None) -> DiscoveryPage: ...
    async def fetch(self, request: FetchRequest) -> FetchPage: ...
    def normalize(self, page: FetchPage) -> list[ObservationCandidate]: ...
```

`FetchRequest`: dataset, provider_symbol, from_date, to_date, cursor; `FetchPage`: tham chiếu bằng chứng gốc, fingerprint của request, fetched_at, các dòng dữ liệu, next_cursor, mức độ đầy đủ, revision phía nguồn. Provider endpoints và domain cấu hình phía server; MCP client không gửi URL tùy ý, query code tùy ý hoặc filesystem path. Tuân thủ license, robots/terms và rate limit, không vượt cơ chế truy cập. Dùng mock fixtures cho unit test; test với nguồn thật chỉ chạy khi bật rõ và có credential hợp lệ.

## 4. Thiết kế database

### 4.1 Quy ước

File SQLite riêng `investment.db` theo [ADR-0003](../adr/0003-investment-database.md), bảng `STRICT`; UUID PK dạng `TEXT` cho entities; ngày định giá lưu `YYYY-MM-DD`; publication/ingestion lưu UTC RFC 3339 có độ dài cố định. Giá trị tiền/giá/rates/weights lưu `TEXT` thập phân chuẩn hóa và đọc bằng `Decimal`, không so sánh hoặc sắp xếp bằng SQL; kiểm tra miền giá trị tại lớp ứng dụng. Analytics chuyển sang float64 với tolerance rõ. Rate luôn dạng fraction (5% = 0.05), currency ISO 4217, units explicit, JSON dạng `TEXT` chỉ cho metadata đa dạng, không thay các cột truy vấn cốt lõi. NULL = unknown, 0 = documented zero. Bật `foreign_keys` trên mọi connection. Tất cả FK/revision constraints phải có migration/test. Khoảng hiệu lực không chồng lấn được kiểm tra trong transaction ghi hoặc bằng trigger, vì SQLite không có exclusion constraint.

### 4.2 Schema logic (tên bảng mục tiêu)

| Bảng                                         | Trường chính                                                                                                                                                                   | Ràng buộc / mục đích                                                                                                   |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| `instrument`                                 | id, code, name, asset_type, domicile, currency, inception_date, termination_date, status                                                                                       | định danh duy nhất; ticker không phải PK; mã đã hủy niêm yết vẫn giữ                                                   |
| `instrument_alias`                           | instrument_id, provider_id, symbol, valid_from, valid_to                                                                                                                       | ánh xạ lịch sử; không chồng lấn cùng nguồn/symbol                                                                      |
| `fund_profile`                               | instrument_id, manager, fund_type, fund_strategy, valuation_schedule, fee_info, valid_from/to, published_at                                                                    | metadata có version                                                                                                    |
| `benchmark_assignment`                       | fund_id, benchmark_instrument_id, benchmark_basis, effective_from/to, published_at, artifact_id                                                                                | benchmark có hiệu lực theo ngày; không chồng lấn                                                                       |
| `provider`                                   | id, code, status, policy_version, dataset_permissions                                                                                                                          | cấu hình nguồn và quyền                                                                                                |
| `source_artifact`                            | id, provider_id, canonical_url, fetched_at, content_sha256, media_type, storage_ref, license_tag, published_at                                                                 | bằng chứng gốc và hash; không lưu URL chứa credential                                                                  |
| `series`                                     | id, dataset, instrument_id nullable, geography, frequency, measure, unit, currency, return_basis, provider_id, variant_key                                                     | định danh logic duy nhất (NULL-safe); chuỗi macro không nhất thiết có instrument                                       |
| `observation`                                | id, series_id, period_start, period_end, value, published_at nullable, observed_at, available_at, ingested_at, revision, artifact_id, quality_state, supersedes_id, value_hash | bất biến, kể cả `quality_state`; unique(series_id, period_end, revision); không ghi trùng giá trị chuẩn hóa giống nhau |
| `observation_reconciliation`                 | canonical_series_id, period_end, selected_observation_id, selection_reason, valid_from/to, policy_version                                                                      | sau MVP, khi có nguồn thứ hai; chọn nguồn theo policy có lịch sử; không trộn provider tùy tiện                         |
| `fund_distribution`                          | instrument_id, ex_date, pay_date, cash_per_unit, currency, distribution_type, artifact_id, published_at                                                                        | sự kiện phân phối; idempotent, có revision khi cần                                                                     |
| `holding_snapshot`                           | id, fund_id, as_of_date, published_at, available_at, revision, artifact_id, coverage, quality_state                                                                            | giữ báo cáo từng phiên bản                                                                                             |
| `holding_line`                               | snapshot_id, line_no, security_id nullable, raw_name, asset_class, issuer_group_id nullable, sector_id nullable, weight, quantity, value, currency                             | unique(snapshot_id,line_no); ghi rõ phần dư chưa biết                                                                  |
| `issuer_group` / `security_group_assignment` | group_id, security_id, effective dates, artifact_id, available_at                                                                                                              | lịch sử thành viên nhóm, không hard-code mã thuộc Vingroup                                                             |
| `sync_checkpoint`                            | provider_id, series_id/dataset, cursor, high_water_date, last_success_at                                                                                                       | checkpoint commit cùng transaction với dữ liệu                                                                         |
| `job`                                        | id, owner, type, status, request_json, request_hash, idem_key, attempt, max_attempts, lease_until, next_retry_at, created/started/finished_at                                  | unique(owner, type, idem_key), index(status,next_retry_at)                                                             |
| `job_item`                                   | id, job_id, target, status, counts, checkpoint, error_code, safe_message                                                                                                       | mục độc lập; không trùng target trong cùng job                                                                         |
| `quality_issue`                              | id, job_item_id, series_id, date, rule_code, candidate_json, severity, evidence_ref, status, resolution                                                                        | lưu dữ liệu bị cách ly và kết quả xử lý                                                                                |
| `metric_run`                                 | id, owner, formula_version, dataset_fingerprint, requested_window, actual_window, as_of, params_json, created_at                                                               | định danh phép tính, bất biến                                                                                          |
| `metric_value`                               | run_id, instrument_id, metric_key, value nullable, reason_code, sample_count, unit, effective_start/end                                                                        | unique(run_id,instrument_id,metric_key)                                                                                |
| `backtest_run`                               | id, owner, params_json, method_version, input_fingerprint, status, created_at                                                                                                  | chạy lại đúng kịch bản                                                                                                 |
| `backtest_point`                             | run_id, period_end, equity_value, units_value, external_cashflow, cash_balance, fees, return_value, real_value                                                                 | unique(run_id,period_end)                                                                                              |
| `audit_event`                                | id, actor, action, resource, correlation_id, outcome, timestamp                                                                                                                | không chứa secret; thời gian lưu có kiểm soát                                                                          |

Mọi `artifact_id` là FK tới `source_artifact`. Chỉ tạo bảng ở milestone bắt đầu dùng nó:

| Milestone            | Bảng                                                                                                                              |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| M1                   | `provider`, `instrument`, `instrument_alias`, `source_artifact`, `series`, `observation`                                          |
| M2                   | `fund_profile`, `benchmark_assignment`, `fund_distribution`, `job`, `job_item`, `sync_checkpoint`, `quality_issue`, `audit_event` |
| M3                   | `metric_run`, `metric_value`                                                                                                      |
| M4                   | `holding_snapshot`, `holding_line`, `issuer_group`, `security_group_assignment`                                                   |
| M5                   | `backtest_run`, `backtest_point`                                                                                                  |
| Khi có nguồn thứ hai | `observation_reconciliation`; thiết kế lại đích của `canonical_series_id` trước khi tạo                                           |

Index đề xuất cho observation: `(series_id, period_end DESC, available_at DESC, revision DESC)`, `(series_id, ingested_at)`, `(quality_state, series_id)`; holding snapshot dùng index `(fund_id, as_of_date DESC, available_at DESC)`. Thêm partial index cho lựa chọn hiện hành khi cần. Quy mô ban đầu dự kiến dưới khoảng 1 triệu dòng có cấu trúc; đây là ước tính, không phải SLA. Xem xét lại database theo điều kiện trong [ADR-0003](../adr/0003-investment-database.md).

### 4.3 Loại số đo của chuỗi

| Dataset     | Ví dụ số đo                                                   | Cơ sở lợi nhuận                        |
| ----------- | ------------------------------------------------------------- | -------------------------------------- |
| fund_nav    | nav_per_unit, adjusted_nav, total_nav, outstanding_units      | NAV gốc / total return                 |
| etf_market  | open, high, low, close, volume, traded_value, bid, ask        | price hoặc adjusted price (ghi rõ)     |
| index       | level                                                         | price_index hoặc total_return_index    |
| macro       | cpi_level, mom_rate, yoy_rate, gdp_real_growth, fdi_disbursed | đơn vị theo công bố                    |
| rate        | deposit_annual_rate, government_yield, policy_rate            | annual effective / simple (ghi rõ)     |
| asset_price | gold_buy, gold_sell, fx_mid                                   | tiền tệ báo giá, đơn vị, chiều báo giá |

Lưu giá trị gốc của nguồn và metadata chuẩn hóa, tránh trùng lặp không cần thiết. Khi đổi đơn vị, ghi hệ số, đơn vị/giá trị gốc và bằng chứng nguồn. NAV trên mỗi CCQ không phải AUM. Không trộn price, NAV và TRI trong một chuỗi.

### 4.4 Ngữ nghĩa thời gian và revision

- `period_end` là ngày mà quan sát đại diện; `published_at` là thời điểm công bố theo nguồn; `ingested_at` là lúc lưu lần đầu; `available_at` là thời điểm sớm nhất hệ thống chứng minh được đã biết quan sát. Khi không xác minh được thời điểm công bố, dùng thời điểm nhập và đánh dấu độ không chắc chắn.
- Truy vấn `as_of` chỉ dùng quan sát đã có tại timestamp đó, chọn tất định trong các version hợp lệ theo policy và revision. Chế độ xem mới nhất là `as_of=now`. Dữ liệu lịch sử nhập vào mà không rõ ngày công bố không được coi là đã có trong quá khứ.
- Revision: giá trị chuẩn hóa và ánh xạ bằng chứng giống nhau thì không ghi trùng; giá trị thay đổi tạo revision mới kèm con trỏ supersedes, giữ bản gốc. MVP chưa chọn giữa nhiều nguồn; khi có nguồn thứ hai, việc chọn nguồn chuẩn phải được version và không lấy trung bình ngầm.
- Mọi metric/backtest gồm fingerprint của dataset (ID chuỗi/version và hash tham số), version phương pháp, as_of, khoảng thời gian thực tế và tóm tắt nguồn. Lưu manifest và bằng chứng của lần chạy để chạy lại. Nếu dữ liệu lưu trữ không còn, trả về giới hạn tái lập.

## 5. Thu thập, lập lịch và chất lượng

### 5.1 Pipeline

```text
Kiểm tra request được phép -> Xác định dataset/provider+symbol -> Tạo job idempotent
-> Claim item kèm lease -> Tải trang có giới hạn và timeout -> Lưu bằng chứng
-> Parse -> Chuẩn hóa -> Kiểm tra -> Cách ly dữ liệu lỗi
-> Transaction: thêm observation + checkpoint + số đếm -> Tiếp tục các trang
-> Chốt trạng thái -> Ghi metric/audit -> Trả bản tóm tắt có cấu trúc
```

- Full backfill chia theo công cụ và khoảng thời gian (mặc định 12 tháng với dữ liệu ngày; giới hạn cấu hình theo provider). Sync tăng dần chạy từ checkpoint và lấy chồng lên kỳ trước để phát hiện revision (mặc định 7 ngày dương lịch với dữ liệu ngày, 3 kỳ với dữ liệu tháng).
- Commit dữ liệu và checkpoint trong cùng transaction. Thực thi at-least-once và an toàn khi restart; idempotency tránh trùng quan sát logic và tác động phụ.
- Atomic claim bằng transaction `BEGIN IMMEDIATE` ngắn, không giữ transaction khi gọi mạng; dùng lease và heartbeat, thu hồi lease hết hạn; tránh sync đồng thời cùng provider/chuỗi/khoảng thời gian khi có thể. Retry timeout tạm thời/429/5xx bằng exponential backoff có giới hạn kèm jitter và Retry-After của nguồn. Không retry vô hạn; không retry lỗi vĩnh viễn 401/403 hoặc schema không tương thích khi chưa được xử lý.
- Trạng thái: QUEUED, RUNNING, RETRY_WAIT, SUCCEEDED, PARTIALLY_SUCCEEDED, FAILED, CANCEL_REQUESTED, CANCELLED. Lỗi ở từng item không làm mất kết quả đã thành công. Hủy theo kiểu hợp tác tại checkpoint, không xóa dữ liệu đã commit.
- Scheduler một leader qua lease row trong `investment.db`, lưu schedule và run key với unique constraint để tránh chạy trùng khi restart hoặc có nhiều tiến trình trên cùng máy. Dùng lịch địa phương Asia/Ho_Chi_Minh. NAV theo lịch định giá của quỹ (không mặc định hằng ngày); dữ liệu thị trường EOD sau khi công bố; macro hằng tháng khi phát hành hoặc kiểm tra hằng tuần; holdings hằng tháng theo độ trễ công bố. Không tự tạo lịch giả.
- Feature flag của scheduler tắt cho đến khi operator duyệt nguồn. Cung cấp sync thủ công và dry-run.

### 5.2 Chính sách chất lượng dữ liệu

| Quy tắc                                              | Xử lý                                                                    |
| ---------------------------------------------------- | ------------------------------------------------------------------------ |
| Giá/NAV/chỉ số không dương hoặc decimal không hợp lệ | Từ chối/cách ly                                                          |
| Ngày, múi giờ, tiền tệ, đơn vị, schema không hợp lệ  | Từ chối/cách ly                                                          |
| Quan sát trùng giống hệt                             | Bỏ qua theo idempotency                                                  |
| Giá trị mâu thuẫn giữa các provider                  | Sau MVP: cảnh báo; dùng policy ưu tiên nguồn rõ ràng hoặc duyệt thủ công |
| Thiếu ngày định giá dự kiến                          | Ghi nhận khoảng trống; không điền số 0                                   |
| Lợi nhuận bất thường / gián đoạn giống chia tách     | Gắn cờ; kiểm tra sự kiện doanh nghiệp, không tự cắt ngưỡng               |
| Quan hệ AUM/số CCQ lệch quá độ chính xác của nguồn   | Cảnh báo và đối chiếu                                                    |
| Tỷ trọng holdings âm hoặc >100%                      | Kiểm tra theo mandate và cơ sở exposure; không mặc định mọi quỹ chỉ long |
| Tổng holdings <100%                                  | Lưu phần dư/độ phủ; không chuẩn hóa lại công bố chưa đầy đủ              |
| Không có thời điểm công bố đã xác minh               | Dùng thời điểm nhập; đánh dấu giới hạn point-in-time                     |
| So sánh price index với NAV điều chỉnh               | Cảnh báo, hoặc từ chối TE/alpha ở strict mode                            |
| Dữ liệu cũ hơn lịch của provider                     | Đánh dấu STALE; trả tuổi dữ liệu và nguồn                                |
| Thiếu tỷ giá quy đổi                                 | Trả unavailable cho phép tổng hợp nhiều tiền tệ                          |

`observation.quality_state` chỉ nhận ACCEPTED hoặc ACCEPTED_WITH_WARNING và cố định lúc ghi. Dữ liệu QUARANTINED chỉ nằm ở `quality_issue`, không vào `observation`; khi được duyệt, ghi thành observation mới với `available_at` là lúc duyệt. SUPERSEDED không được lưu mà suy ra từ `supersedes_id` của các revision đã biết tại `as_of`. Sửa dữ liệu luôn tạo revision mới. Only authorized, auditable review resolves quarantine; no silent mutation of source evidence. Daily quality report: coverage, missing periods, conflict counts, stale series, quarantined rows, first/last observations. No quality metric conflates absent data with a valid zero return.

## 6. Đặc tả tính toán

### 6.1 Quy tắc dữ liệu chung

- Analytics dùng `frequency` được khai báo (mặc định tháng khi so sánh nhiều quỹ; ngày/tuần chỉ khi quan sát và lịch hỗ trợ). Dùng mức định giá chính thức cuối cùng trong kỳ; phải có giới hạn staleness và đánh dấu thiếu nếu không hợp lệ. Không nhìn trước, không nội suy. Xếp hạng cần khoảng thời gian chung nghiêm ngặt: giao của các mốc đã xác minh trên mọi công cụ; không cộng dồn lợi nhuận qua tháng bị thiếu.
- Tính N lợi nhuận tháng cần N+1 mức tháng hợp lệ. Thiếu một quan sát làm gián đoạn khoảng lợi nhuận; số lợi nhuận là số kỳ khớp được, không phải số dòng gốc. So sánh nghiêm ngặt dùng các khoảng liên tiếp, đã căn kỳ và ghi ngày đầu/cuối thực tế.
- Lợi nhuận lưu dạng fraction, khi hiển thị có thể dùng %. Mặc định cần 36 lợi nhuận tháng liên tiếp cho Sharpe/Sortino/alpha/beta/TE; nên dùng ≥60 để xếp hạng chắc chắn hơn; trả thiếu dữ liệu khi chưa đạt ngưỡng. MDD có thể báo cáo trên mọi lịch sử hợp lệ kèm tần suất và độ phủ; không so sánh lịch sử khác độ dài như MDD cùng kỳ.
- Nếu NAV gốc chưa điều chỉnh có phân phối tiền mặt, dùng chuỗi total return từ provider đã xác minh. Nếu không có, chỉ điều chỉnh theo sự kiện khi biết ngày, số tiền, hệ số chia tách và quy ước tái đầu tư. Nếu vẫn thiếu, ghi nhãn cơ sở price/NAV chưa điều chỉnh. Không tính hai lần cổ tức hoặc phí đã phản ánh trong NAV.
- Benchmark: dùng total return chính thức khi phù hợp. TE của ETF dùng đúng benchmark đã công bố và đúng version. Nếu benchmark đổi trong kỳ, chia đoạn hoặc dựng chỉ số nối đã kiểm định theo quy tắc rõ ràng; nếu không thì trả unavailable.
- Khớp ngày cho beta, alpha, TE, TD và correlation: lấy mức benchmark đúng ngày định giá NAV của quỹ tại cả hai đầu kỳ. Nếu ngày đó không có, lấy phiên gần nhất trước đó, cách tối đa 5 ngày dương lịch; quá hạn thì kỳ đó bị thiếu. Không lấy phiên sau ngày định giá. Risk-free tính trên cùng khoảng ngày. Kết quả ghi số kỳ phải lùi ngày. Mức 5 ngày là giá trị ban đầu, đối chiếu lại với lịch định giá thật sau M0.
- Mọi giá trị tính trên quan sát gốc chưa làm tròn; chỉ làm tròn khi hiển thị. Dùng độ lệch chuẩn mẫu `ddof=1`; hệ số năm hóa K=12 với tháng, 52 với tuần, 252 với ngày theo quy ước giao dịch (tham số phương pháp, không phải cam kết về lịch).
- Mỗi metric trả `status`, `value`, `unit`, `n`, `window`, `basis`, `warnings`, `reason_code`. NaN/Infinity được serialize thành null kèm lý do.

### 6.2 Lợi nhuận và lạm phát

Gọi P(t) là mức wealth/NAV dương hợp lệ; r(t) = P(t)/P(t-1) - 1. Khi có khoản phân phối tiền mặt D trên mỗi đơn vị đã xác minh trong kỳ và không có chia tách, quy ước tái đầu tư đơn giản cuối kỳ là r(t)=(P(t)+D(t))/P(t-1)-1; dùng tái đầu tư tại ex-date và nối chuỗi khi có hệ số chính xác. Tách riêng chuỗi NAV gốc và chuỗi điều chỉnh.

| Metric                         | Công thức / yêu cầu                                                                                                                                    |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Lợi nhuận nắm giữ              | product(1+r) - 1                                                                                                                                       |
| CAGR                           | (wealth cuối/wealth đầu)^(1/số năm)-1; với N tháng liên tiếp đầy đủ: số mũ 12/N; ghi rõ quy ước                                                        |
| Lợi nhuận theo thời gian (TWR) | nối lợi nhuận các kỳ con; tách tại thời điểm có dòng tiền ngoài, không tính dòng tiền ngoài là lợi nhuận                                               |
| Lợi nhuận theo dòng tiền (MWR) | giải dòng tiền chiết khấu theo ngày, gồm giá trị thanh lý cuối kỳ (XIRR); nếu không có nghiệm hoặc nghiệm không duy nhất thì trả unavailable kèm lý do |
| CPI lũy kế                     | CPI_end/CPI_start - 1 với các mức cùng base; hoặc nối các hệ số MoM tháng đã xác minh                                                                  |
| Lợi nhuận thực trong kỳ        | (1+r_nominal)/(1+inflation_period)-1                                                                                                                   |
| CAGR thực                      | (1+CAGR_nominal)/(1+CAGR_CPI)-1 với cùng ngày và cùng cách năm hóa                                                                                     |

CPI bình quân 11 tháng hoặc CAGR của CPI bình quân năm không dùng thay CPI mức giá đầu/cuối kỳ. Không nối CPI YoY theo từng tháng. Logic quyết định lịch sử phải tính độ trễ công bố CPI; khi khử lạm phát ex-post, có thể dùng CPI của kỳ đã công bố nếu ghi rõ mode. CPI cá nhân (tùy chọn tương lai) phải có tài liệu về tỷ trọng, cùng hàng hóa và cùng base; không trình bày như CPI chính thức. Chỉ số giá vàng không phải giá thanh lý vàng bán lẻ.

### 6.3 Drawdown và phục hồi

- Dựng wealth W(0)=1, W(t)=W(t-1)\*(1+r(t)); không có dòng tiền ngoài.
- Đỉnh lũy kế H(t)=max(W(0)..W(t)); drawdown DD(t)=W(t)/H(t)-1; MDD=min(DD).
- Trả peak_date, trough_date, recovery_date (quan sát đầu tiên sau đáy có W>=đỉnh trước đó), peak_to_recovery_days, trough_to_recovery_days, current_drawdown, status=RECOVERED/ONGOING. Quy tắc chọn khi bằng nhau phải tất định: đáy sớm nhất có DD nhỏ nhất; đỉnh cuối cùng tại hoặc trước đáy có cùng mức đỉnh; ghi rõ tolerance.
- Nếu không giảm: MDD=0, recovery không áp dụng. Nếu chưa phục hồi, recovery_date=null, báo số ngày đã qua ở dạng censored, không dự báo.
- MDD theo tháng/cuối năm có thể thấp hơn mức lỗ thật trong kỳ; công bố rõ tần suất và độ phủ quan sát.

### 6.4 Metric điều chỉnh theo rủi ro

Gọi r_f, r_b là lợi nhuận kỳ hợp lệ đã ghép cặp; r_rf là lãi suất phi rủi ro được căn theo kỳ và **đã biết tại đầu kỳ** khi dùng làm ngưỡng đầu tư. Với lợi suất năm hiệu dụng y, lãi trong kỳ nắm giữ là (1+y)^(days/daycount)-1; với lãi suất năm đơn là y\*days/daycount. Không coi lợi suất là lợi nhuận trái phiếu đã thực hiện. Mặc định dùng proxy lợi suất chính phủ ngắn hạn có tài liệu; nếu không có, không tính Sharpe/alpha trừ khi chọn rõ phương án thay thế kèm cảnh báo. Lãi suất tiền gửi là proxy để so sánh, không tự động là lãi suất phi rủi ro.

| Metric                     | Quy ước                                                                                                                                      |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Volatility                 | stdev_s(r_f)\*sqrt(K)                                                                                                                        |
| Sharpe                     | mean(r_f-r_rf)/stdev_s(r_f-r_rf)\*sqrt(K)                                                                                                    |
| Sortino                    | mean(r_f-MAR)/sqrt(mean(min(r_f-MAR,0)^2))\*sqrt(K); MAR là ngưỡng theo kỳ, phải ghi rõ; mặc định là risk-free nếu được chỉ định             |
| Beta                       | Cov_s(r_f-r_rf, r_b-r_rf)/Var_s(r_b-r_rf)                                                                                                    |
| Alpha                      | Hệ số chặn của hồi quy lợi nhuận vượt trội; alpha năm hóa số học = intercept\*K; báo cáo intercept theo kỳ, độ phù hợp của mô hình và cỡ mẫu |
| Tracking error             | stdev_s(r_f-r_b)\*sqrt(K)                                                                                                                    |
| Tracking difference        | CAGR_f - CAGR_b trên cùng ngày; báo riêng chênh lệch lũy kế nếu được yêu cầu                                                                 |
| Tương quan                 | Pearson trên lợi nhuận kỳ đã căn; không dùng mức giá                                                                                         |
| Down/up capture (tùy chọn) | lợi nhuận trung bình nhân trên các kỳ benchmark giảm/tăng đã ghép cặp, ghi rõ cỡ mẫu; unavailable nếu mẫu số bằng 0                          |

Mẫu số bằng 0, benchmark không đổi, không có kỳ giảm hợp lệ, thiếu risk-free, chưa đủ số kỳ tối thiểu hoặc dữ liệu không hợp lệ đều trả `null` kèm lý do (không trả vô cực hoặc 0). Sharpe và Sortino theo quy ước số học, không phải CAGR chia volatility. Mọi metric mang version phương pháp (ban đầu là `investment_metrics_v1`). Khoảng tin cậy và chẩn đoán mô hình là phần bổ sung tùy chọn; không suy ra sự chắc chắn từ mẫu nhỏ.

### 6.5 Lợi nhuận cuốn chiếu và so sánh

Tính total return cuốn chiếu trên 12/36/60 tháng liên tiếp và lợi nhuận năm hóa cho kỳ ≥12 tháng. Ghi số cửa sổ, min/max, trung vị, p10/p90 (ghi rõ cách nội suy), tỷ lệ kỳ dương, tỷ lệ vượt benchmark, mức lỗ lớn nhất, lợi nhuận thực. Một cửa sổ 36 tháng gồm đúng 36 lợi nhuận/37 quan sát hợp lệ. Các cửa sổ chồng lấn phụ thuộc thống kê với nhau; không hiểu các tỷ lệ này là xác suất độc lập hoặc khả năng thành công trong tương lai.

Chế độ so sánh: `COMMON_WINDOW` (mặc định khi xếp hạng), `OWN_HISTORY` (chỉ để mô tả). Phân nhóm theo cơ sở lợi nhuận, tiền tệ và khả năng so sánh benchmark. Kết quả bị thiếu thì không xếp hạng. Không so sánh giá thị trường ETF với NAV quỹ khi chưa ghi rõ hai cơ sở không tương đương. Phương pháp chấm điểm sơ bộ nằm ngoài bản phát hành này; giữ sẵn đầu vào phân tích cho việc chấm điểm sau này.

### 6.6 Độ tập trung và trùng lặp holdings

- Tỷ trọng top-N, exposure theo issuer/ngành/nhóm, HHI=sum(weights^2) trên tỷ trọng danh mục đã công bố (ghi độ phủ và cách xử lý tiền mặt/phần chưa biết; không ép chuẩn hóa).
- Vingroup và các nhóm khác lấy từ ánh xạ issuer group có version, hiệu lực tại as_of; không cố định danh sách ticker trong analytics.
- Trùng lặp theo cặp = sum(min(w_i^A,w_i^B)) theo định danh chứng khoán; phần chưa công bố khiến kết quả là mức trùng lặp tối thiểu đã biết; hiển thị phần dư và độ phủ.
- Tỷ trọng chứng khoán cơ sở trong danh mục = tỷ trọng nắm trực tiếp + sum(tỷ trọng quỹ \* tỷ trọng holding trong quỹ). Tách riêng phần chưa biết, tiền mặt, trái phiếu và holdings lồng nhau; giới hạn đệ quy và phát hiện vòng lặp nếu hỗ trợ quỹ đầu tư vào quỹ.
- Premium/discount của ETF = market_close/NAV_per_unit-1, cùng ngày và đơn vị. Spread tương đối = (ask-bid)/((ask+bid)/2) khi báo giá hợp lệ; giá trị và khối lượng giao dịch theo đúng ngày. Không tự suy ra spread từ OHLC.

## 7. Backtest và stress test (sau MVP)

### 7.1 Đầu vào

- Công cụ và tỷ trọng mục tiêu có tổng bằng 1 trong tolerance, tiền tệ cơ sở VND. Cho phép tiền mặt; chưa hỗ trợ short/margin. Khai báo ngày bắt đầu, ngày kết thúc, vốn ban đầu, lịch góp vốn, tần suất tái cân bằng (none/monthly/quarterly/yearly), chi phí và quy tắc khớp lệnh, chuỗi lạm phát, mốc as_of, `availability_mode`.
- Mọi backtest khai báo `availability_mode` (xem bảng dưới). Ở cả hai mode, lệnh khớp tại phiên định giá/giao dịch hợp lệ kế tiếp, không khớp ở mức giá chỉ biết sau khi ra quyết định.
- Gồm cả quỹ chưa niêm yết/đã chấm dứt khi có bằng chứng; không giả định tập quỹ còn tồn tại hiện nay đã có suốt giai đoạn. Không giao dịch trước ngày thành lập quỹ. Khi thiếu giá hợp lệ: mặc định báo lỗi ở cả hai mode; chỉ giữ tiền mặt hoặc dời lịch khi request chọn rõ, không âm thầm bỏ tỷ trọng.
- Phí: cấu hình được hoa hồng, phí mua lại, slippage/spread, thuế (là giả định ghi rõ). NAV đã trừ phí quản lý quỹ thì không trừ lần nữa. Mua vàng theo giá bán của đơn vị kinh doanh, thanh lý theo giá mua; tiền gửi tính theo lãi suất/kỳ hạn đã thỏa thuận và quy tắc rút trước hạn nếu có mô hình hóa, không dùng lãi suất hiện tại cho mọi năm trước.

| Mode                 | Dữ liệu được dùng tại ngày quyết định t                                                 | Dùng khi                                                           |
| -------------------- | --------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `EX_POST` (mặc định) | Quan sát có `period_end` ≤ t, lấy revision mới nhất theo `as_of` của lần chạy           | Tỷ trọng, lịch góp vốn và lịch tái cân bằng cố định trước khi chạy |
| `STRICT_PIT`         | Quan sát có `period_end` ≤ t và `available_at` ≤ t, lấy revision mới nhất đã biết tại t | Bắt buộc khi quyết định phụ thuộc vào tín hiệu từ dữ liệu          |

- `EX_POST` trả lời câu hỏi "danh mục này đã diễn biến thế nào", không chứng minh quyết định có thể đưa ra trong quá khứ. Kết quả luôn kèm cảnh báo `EX_POST_AVAILABILITY`.
- Dữ liệu backfill không xác minh được ngày công bố có `available_at` là lúc nhập (§4.4), nên `STRICT_PIT` không dùng được cho giai đoạn trước đó. Khi thiếu dữ liệu hợp lệ, trả `DATA_INSUFFICIENT` kèm khoảng thời gian bị thiếu; không tự chuyển sang `EX_POST`.
- `availability_mode` nằm trong `params_json`, fingerprint và kết quả. Không so sánh hai danh mục chạy khác mode.

### 7.2 Hạch toán

- Theo dõi tiền mặt, số đơn vị từng công cụ, nạp/rút vốn ngoài, giao dịch, phí và định giá. Tái cân bằng theo giá khớp được với quy tắc làm tròn tất định; không để tiền mặt hoặc số lượng âm trừ khi sau này hỗ trợ rõ. Vốn góp không tính là lợi nhuận thị trường.
- Duy trì chuỗi wealth theo thời gian đã chuẩn hóa dựa trên thời điểm dòng tiền, số dư tài khoản, vốn góp ròng, giá trị cuối kỳ danh nghĩa và thực, XIRR, MDD, drawdown lớn nhất/hiện tại, volatility, turnover, số vốn góp, phí, chuỗi tương quan khi hợp lệ và giá trị danh mục từng kỳ.
- Lãi tiền mặt là giả định ghi rõ và là chuỗi riêng. Khử lạm phát bằng CPI theo ngày gốc; ghi quy ước thời điểm cho vốn góp theo giá trị thực.
- Stress test: cú sốc tất định có tên cho từng loại tài sản (ví dụ cổ phiếu -30%, vàng -15%, trái phiếu -5%, giả định lạm phát năm +6%), tính cú sốc danh mục theo tỷ trọng. Kịch bản chỉ để minh họa, không phải dự báo hay bảo đảm; phân biệt rõ stress tĩnh với chạy lại lịch sử.
- Báo cáo độ phủ, giai đoạn hợp lệ, phương pháp, độ trễ giao dịch, chi phí, giả định và fingerprint của dataset. So sánh các danh mục với cùng giai đoạn, thời điểm dòng tiền và giả định chi phí.

## 8. Đặc tả tool MCP

### 8.1 Quy ước chung

- Giữ nguyên tên/chữ ký/ngữ nghĩa của 10 tool hiện có. Job tài chính mới dùng bảng/namespace riêng và tiền tố trong định danh, hoặc tool tác vụ tài chính mới; không nhầm lẫn với task ID của tài liệu.
- Dùng Pydantic schema; kiểm tra mọi đầu vào, không nhận SQL, URL, biểu thức Python hoặc filesystem path tùy ý. Ngày ISO YYYY-MM-DD; timestamp UTC RFC3339; serialize Decimal nhất quán (số tiền là chuỗi thập phân, tỷ lệ dạng fraction là số hữu hạn kèm đơn vị).
- `limit` mặc định 100, tối đa 500 mỗi trang; cursor opaque gắn với query+as_of. Tối đa 20 công cụ cho một lần so sánh tương tác (cấu hình được; batch bất đồng bộ tối đa 100). Tối đa 10 năm cho một lần đọc tương tác, có giới hạn số điểm, ví dụ 10,000; khoảng truy vấn cấu hình được. Từ chối truy vấn quá rộng bằng lỗi có hướng dẫn; không âm thầm cắt bớt. Export có giới hạn và phải được phép.
- Metadata chung: `schema_version`, `request_id`, `as_of`, `dataset_fingerprint`, `source_refs`, `warnings`, `coverage`, `next_cursor` khi phù hợp. Kết quả rỗng và kết quả một phần phải được ghi rõ.
- Lỗi: `INVALID_ARGUMENT`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `IDEMPOTENCY_CONFLICT`, `RATE_LIMITED`, `SOURCE_UNAVAILABLE`, `DATA_INSUFFICIENT`, `INCOMPATIBLE_BASIS`, `QUALITY_BLOCKED`, `QUERY_TOO_LARGE`, `INTERNAL_ERROR`. Trả thông báo đã lọc, request_id, cờ bool retryable; response không chứa secret hoặc stack trace.

### 8.2 Tool mới

| Tool                           | Đầu vào bắt buộc/quan trọng                                                                                  | Kết quả                                                   | Chế độ / scope                           | Milestone |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------- | ---------------------------------------- | --------- |
| `list_instruments`             | asset_types?, status?, cursor?, limit?                                                                       | danh mục công cụ kèm alias, ngày thành lập, benchmark     | read / investment:read                   | M1        |
| `sync_fund_nav`                | fund_codes[], from_date, to_date, provider?, idempotency_key                                                 | ID tác vụ tài chính và trạng thái queued                  | async / investment:sync                  | M2        |
| `sync_market_index`            | index_codes[], from_date, to_date, basis, provider?, idempotency_key                                         | tác vụ                                                    | async / investment:sync                  | M2        |
| `sync_macro_data`              | series_codes[], from_date, to_date, provider?, idempotency_key                                               | tác vụ (CPI, lãi suất, mã macro)                          | async / investment:sync                  | M2        |
| `sync_asset_price`             | asset_codes[], from_date, to_date, provider?, idempotency_key                                                | tác vụ                                                    | async / investment:sync                  | M4        |
| `sync_fund_holdings`           | fund_codes[], from_date, to_date, idempotency_key                                                            | tác vụ                                                    | async / investment:sync                  | M4        |
| `get_financial_task_status`    | task_id                                                                                                      | trạng thái, số item, trạng thái retry/cancel              | read / owner + investment:read           | M2        |
| `get_financial_task_result`    | task_id, cursor?, limit?                                                                                     | kết quả item theo trang, bằng chứng, số đếm chất lượng    | read / owner + investment:read           | M2        |
| `retry_financial_task`         | task_id, idempotency_key                                                                                     | chỉ retry các item đủ điều kiện                           | write / owner + investment:sync          | M2        |
| `cancel_financial_task`        | task_id                                                                                                      | trạng thái hủy theo kiểu hợp tác                          | write / owner + investment:sync          | M2        |
| `get_fund_history`             | fund_code, measure, from_date, to_date, provider?, as_of?, cursor?                                           | chuỗi NAV/AUM kèm nguồn gốc                               | read / investment:read                   | M1        |
| `get_market_history`           | index_code, basis, from_date, to_date, as_of?, cursor?                                                       | chuỗi mức chỉ số                                          | read / investment:read                   | M2        |
| `get_macro_history`            | series_code, from_date, to_date, as_of?, cursor?                                                             | quan sát lãi suất/CPI/macro                               | read / investment:read                   | M2        |
| `get_asset_history`            | asset_code, measure, from_date, to_date, as_of?, cursor?                                                     | giá/lãi suất của ETF, FX, vàng, tiền gửi                  | read / investment:read                   | M4        |
| `calculate_fund_metrics`       | fund_code, from_date, to_date, frequency, basis, benchmark_code?, rf_series?, cpi_series?, as_of?, metrics[] | lần chạy metric, giá trị và lý do                         | bounded read/calculate / investment:read | M3        |
| `compare_funds`                | fund_codes[], from_date, to_date, frequency, comparison_mode, các tham số như trên                           | metric đã căn kỳ và điều kiện so sánh                     | bounded calculate / investment:read      | M3        |
| `get_fund_holdings`            | fund_code, valuation_date?, as_of?, cursor?                                                                  | snapshot đã công bố, độ phủ, nguồn                        | read / investment:read                   | M4        |
| `calculate_portfolio_exposure` | positions[], valuation_date, as_of?                                                                          | exposure/trùng lặp và phần chưa biết                      | calculate / investment:read              | M4        |
| `backtest_portfolio`           | allocations[], window, flows, rebalance, costs, as_of, availability_mode?, idempotency_key                   | ID tác vụ tài chính; kết quả có run_id                    | async / investment:simulate              | M5        |
| `get_backtest_result`          | run_id, cursor?, limit?                                                                                      | tóm tắt, giá trị danh mục/giao dịch/bằng chứng theo trang | read / owner + investment:read           | M5        |
| `stress_test_portfolio`        | allocations[], shocks[], base_currency                                                                       | kịch bản lỗ, ghi rõ là giả định                           | calculate / investment:simulate          | M5        |
| `check_data_quality`           | dataset?, instrument_codes?, from_date?, to_date?, cursor?                                                   | độ phủ, vấn đề, nguồn gốc                                 | read / investment:read                   | M2        |
| `get_sync_status`              | provider?, dataset?, cursor?                                                                                 | checkpoint, độ trễ, lần chạy cuối, độ phủ                 | read / investment:read                   | M2        |
| `export_research_report`       | run_id, destination_alias, format, idempotency_key                                                           | tác vụ export và tham chiếu Drive khi thành công          | async / investment:export                | M6        |

Milestone là thời điểm sớm nhất tool được đăng ký. `list_instruments` trả benchmark là `null` cho đến khi có `benchmark_assignment` ở M2. Không công bố tool trả về lỗi "chưa triển khai". Retry/cancel của job backtest và export còn yêu cầu scope đã dùng để tạo job đó.

`worker_health` có thể thêm danh sách capability tùy chọn, không nhạy cảm cho tool tài chính nhưng phải giữ các trường cũ. Response health không chứa cấu hình nội bộ chi tiết. Request tốn tài nguyên vượt giới hạn nên chạy bất đồng bộ; chỉ trả `task_id` và trạng thái khi client đã yêu cầu hoặc chấp nhận chế độ này, không đổi cấu trúc response bất ngờ.

### 8.3 Ví dụ: request sync

```json
{
  "fund_codes": ["MBVF", "VCBF-BCF", "FUEVN100"],
  "from_date": "2020-12-01",
  "to_date": "2025-12-31",
  "idempotency_key": "initial-nav-backfill-202012-202512-v1"
}
```

`from_date` lùi về tháng 12/2020 để có mức NAV đầu kỳ: 60 lợi nhuận tháng của 2021–2025 cần 61 mức NAV tháng.

Response minh họa, không phải kết quả chạy thật:

```json
{
  "schema_version": "1.0",
  "task_id": "fin_example_001",
  "status": "QUEUED",
  "accepted_items": 3,
  "request_id": "example_req_001"
}
```

Idempotency theo phạm vi owner (client + subject) + loại job + key. Cùng key và cùng hash của request đã chuẩn hóa thì trả job hiện có; cùng key nhưng request khác thì trả IDEMPOTENCY_CONFLICT; retry và export không được lặp lại item đã thành công.

### 8.4 Ví dụ: request/response metric

```json
{
  "fund_code": "FUEVN100",
  "from_date": "2020-12-31",
  "to_date": "2025-12-31",
  "frequency": "MONTHLY",
  "basis": "FUND_TOTAL_RETURN",
  "benchmark_code": "VN100",
  "rf_series": "VN_GOV_SHORT_YIELD",
  "cpi_series": "VN_CPI_HEADLINE",
  "as_of": "2026-12-19T00:00:00Z",
  "metrics": ["CAGR", "REAL_CAGR", "MDD", "SHARPE", "TRACKING_ERROR"]
}
```

Response minh họa khi thiếu dữ liệu (không bịa metric của quỹ):

```json
{
  "schema_version": "1.0",
  "run_id": "example_run_001",
  "formula_version": "investment_metrics_v1",
  "status": "PARTIAL",
  "instrument": "FUEVN100",
  "requested_window": ["2020-12-31", "2025-12-31"],
  "actual_window": null,
  "as_of": "2026-12-19T00:00:00Z",
  "basis": "FUND_TOTAL_RETURN",
  "frequency": "MONTHLY",
  "dataset_fingerprint": "example_only",
  "coverage": { "required_returns": 60, "eligible_returns": 0 },
  "metrics": [
    {
      "key": "CAGR",
      "value": null,
      "unit": "FRACTION",
      "status": "UNAVAILABLE",
      "reason_code": "MISSING_NAV",
      "n": 0
    },
    {
      "key": "REAL_CAGR",
      "value": null,
      "unit": "FRACTION",
      "status": "UNAVAILABLE",
      "reason_code": "MISSING_NAV",
      "n": 0
    },
    {
      "key": "MDD",
      "value": null,
      "unit": "FRACTION",
      "status": "UNAVAILABLE",
      "reason_code": "MISSING_NAV",
      "n": 0
    },
    {
      "key": "SHARPE",
      "value": null,
      "unit": "RATIO",
      "status": "UNAVAILABLE",
      "reason_code": "MISSING_NAV",
      "n": 0
    },
    {
      "key": "TRACKING_ERROR",
      "value": null,
      "unit": "FRACTION",
      "status": "UNAVAILABLE",
      "reason_code": "MISSING_NAV",
      "n": 0
    }
  ],
  "source_refs": [],
  "warnings": ["No verified monthly NAV series loaded for requested window."]
}
```

Các dòng trong response của `get_*_history` gồm: period_start/end, value, unit, observation_id/revision, published_at, available_at, provider, quality state, vị trí trong artifact. Có next_cursor. Tham chiếu bằng chứng có thể là link nguồn công khai hoặc tham chiếu Drive có kiểm soát truy cập; không bao giờ là signed URL chứa credential.

## 9. Bảo mật, triển khai và vận hành

### 9.1 Kiểm soát truy cập

- Dùng lại transport/xác thực MCP hiện tại. Kiểm tra access token qua identity provider tin cậy đã cấu hình; xác minh danh tính, thời hạn, issuer, audience và scope áp dụng; không tin actor hoặc role do client gửi. Giữ credential dịch vụ phía server và xoay vòng theo chính sách của operator.
- Tách các scope `investment:read`, `investment:sync`, `investment:simulate`, `investment:export`; cấu hình lịch/provider chỉ dành cho admin. Owner là cặp OAuth client + subject như `Principal.owner` hiện có; task/result/export giới hạn theo owner; bảo vệ dữ liệu danh mục riêng và tham số job. Không ảnh hưởng destination/scope tài liệu hiện có.
- Server hiện chỉ kiểm tra một `required_scope` chung cho mọi tool. M1 thêm bước kiểm tra scope theo từng tool tài chính trước khi gọi application service; thiếu scope trả `FORBIDDEN`. Scope chung hiện tại vẫn bắt buộc nhưng không đủ để gọi tool tài chính. Mỗi tool tài chính phải khai báo scope; test thất bại nếu có tool chưa khai báo.
- M0 xác minh IdP cấp được các scope `investment:*` và client MCP xin được chúng, vì metadata OAuth hiện chỉ công bố `required_scope`.
- Áp dụng allowlist nguồn và egress policy rõ ràng qua adapter; bắt buộc allowlist destination cho Drive. Chỉ dùng nguồn công khai/có giấy phép được operator duyệt. Giới hạn kích thước tải, redirect, timeout và content-type; coi văn bản tải về là dữ liệu không tin cậy, không phải lệnh để thực thi. Không cho tải/xuất file tùy ý, chạy shell/SQL hoặc nối chuỗi tool bên ngoài.
- Dùng truy vấn có tham số; `investment.db` chỉ user của worker đọc/ghi được (file mode `0600`), connection của read service mở ở chế độ chỉ đọc; dùng TLS khi phù hợp. Đưa secret vào qua mounted secrets/env, không để trong git, response MCP, bằng chứng gốc hoặc log.
- Không lưu bearer token gốc, số tài khoản hoặc dữ liệu nhạy cảm của người dùng trong source artifact. Hạn chế quyền xem audit và quy định thời gian lưu. Lọc log, giới hạn tần suất theo subject và ngân sách tài nguyên toàn hệ thống; bảo vệ các job chạy lâu.

### 9.2 Docker Compose mục tiêu

```text
nginx (hiện có) -> document-worker (API hiện có + tool đầu tư)
                -> investment-runner (job bền vững)
                -> scheduler (một leader, feature flag tùy chọn)
volume worker-data (hiện có, ổ đĩa cục bộ): worker.db + investment.db
tích hợp Drive / cấu hình OAuth hiện có
Prometheus/Grafana (dùng lại hệ thống đang triển khai)
```

Dùng cấu hình triển khai hiện có; thêm service với profile tương thích. Migration chạy thành bước riêng khi triển khai, readiness chờ đúng schema; các app khởi động không được chạy đồng thời migration không tương thích. Pin image/dependency đã kiểm thử, chạy non-root khi hỗ trợ, có health check và graceful shutdown. Migration chỉ thêm, an toàn trong transaction; sao lưu trước, rollback bằng phiên bản app cũ với schema tương thích, chỉ khôi phục DB khi quy trình vận hành được duyệt. Không tự drop bảng cũ.

### 9.3 Hợp đồng cấu hình (tên đề xuất, đối chiếu với repo trước)

| Key                            | Mục đích                             | Mặc định                                     |
| ------------------------------ | ------------------------------------ | -------------------------------------------- |
| INVESTMENT_ENABLED             | feature flag chính                   | false cho đến khi xong migration/duyệt nguồn |
| INVESTMENT_DATABASE_PATH       | đường dẫn file SQLite                | /data/investment.db                          |
| INVESTMENT_PROVIDER_CONFIG     | allowlist/cấu hình nguồn đã kiểm tra | operator quản lý                             |
| INVESTMENT_SCHEDULER_ENABLED   | job tự động                          | false                                        |
| INVESTMENT_MAX_CONCURRENT_JOBS | ngân sách của runner                 | 2 (tinh chỉnh)                               |
| INVESTMENT_PAGE_LIMIT          | giới hạn trang khi đọc/gọi provider  | 500 (tinh chỉnh)                             |
| INVESTMENT_TASK_LEASE_SECONDS  | lease cho claim/heartbeat            | 120 (tinh chỉnh)                             |
| INVESTMENT_MAX_RETRIES         | số lần retry lỗi tạm thời            | 3                                            |
| INVESTMENT_DEFAULT_TIMEZONE    | ngày địa phương                      | Asia/Ho_Chi_Minh                             |
| INVESTMENT_RAW_RETENTION_DAYS  | thời gian lưu bằng chứng gốc         | phải quyết định trước khi bật xóa            |
| INVESTMENT_METRICS_VERSION     | version phương pháp                  | investment_metrics_v1                        |

Timeout và quota theo từng provider. Template không chứa secret hoặc credential thật. Dùng settings schema an toàn và kiểm tra khi khởi động. Giữ nguyên các biến hiện có.

### 9.4 Giám sát, độ tin cậy và sao lưu

MVP (từ M2) chỉ gồm log có cấu trúc, `get_sync_status` và `check_data_quality`. Prometheus, Grafana và cảnh báo mô tả dưới đây thuộc M6. Sao lưu áp dụng từ M1.

Metric với nhãn có giới hạn: số lượng/trạng thái/thời lượng job, request/lỗi/429 của provider, số observation thêm mới/trùng/bị cách ly, tỷ lệ phủ, lần thành công cuối/độ trễ theo dataset/provider (tránh nhãn theo từng symbol khi số lượng lớn), job đang chạy/lease hết hạn, độ trễ truy vấn, số lần `SQLITE_BUSY`, dung lượng database/WAL, lỗi export. Không đưa user ID, URL/query string, tên tài liệu hoặc key vào nhãn.

Ví dụ cảnh báo (ngưỡng ban đầu, cấu hình được): sync nguồn lỡ 2 chu kỳ công bố dự kiến; job xếp hàng lâu hơn SLA đã cấu hình; lỗi xác thực/provider lặp lại; tỷ lệ cách ly tăng; sao lưu DB thất bại; xuất hiện nhiều hơn một leader của scheduler. Tính đến ngày nghỉ định giá NAV và lịch công bố macro. Readiness phân biệt DB tài chính không khả dụng với trạng thái dịch vụ tài liệu khi có thể.

Sao lưu `investment.db` định kỳ bằng SQLite online backup API, chạy `PRAGMA integrity_check` trên bản sao và diễn tập khôi phục; giữ bản sao lưu `worker.db` riêng. Ghi tài liệu các bước khôi phục, gồm mục tiêu RPO/RTO cần thống nhất; không xóa bằng chứng chỉ vì tác vụ thất bại. Thời gian lưu và quyền lưu artifact gốc phải được duyệt rõ; giữ hash/metadata nếu không được phép giữ nội dung artifact.

## 10. Kiểm thử và tiêu chí nghiệm thu

### 10.1 Test vector đơn vị (tổng hợp, không phải dữ liệu thị trường)

| Trường hợp              | Đầu vào                                               | Kết quả mong đợi                                                    |
| ----------------------- | ----------------------------------------------------- | ------------------------------------------------------------------- |
| Lợi nhuận               | các mức [100,110,99]                                  | +0.10, -0.10, lũy kế -0.01                                          |
| Drawdown đã phục hồi    | các mức [100,120,90,120,132]                          | MDD -0.25; chỉ số đỉnh 1, đáy 2, phục hồi 3                         |
| Chưa phục hồi           | [100,120,90,95]                                       | MDD -0.25; recovery null, ONGOING                                   |
| Không giảm              | [100,105,110]                                         | MDD 0; recovery không áp dụng                                       |
| Lợi nhuận thực          | danh nghĩa 0.10, CPI 0.05                             | 1.10/1.05-1 = 0.0476190476                                          |
| CAGR                    | 100 lên 121, 2 năm                                    | 0.10                                                                |
| Phân phối               | NAV 100 xuống 96, tiền mặt 4, quy ước đã xác minh     | total return 0; lợi nhuận NAV gốc -0.04                             |
| TE giống hệt            | lợi nhuận quỹ và benchmark ghép cặp giống hệt         | TE 0 nếu đủ mẫu                                                     |
| Benchmark lùi ngày      | NAV ngày 31, benchmark gần nhất ngày 29               | dùng mức ngày 29, ghi nhận 1 kỳ lùi ngày                            |
| Benchmark quá hạn       | NAV ngày 31, benchmark gần nhất ngày 25               | kỳ bị thiếu, không dùng phiên sau ngày 31                           |
| Alpha/Beta              | lợi nhuận vượt trội tổng hợp ghép cặp r_f=0.01+2\*r_b | beta 2, alpha theo kỳ 0.01 (benchmark có biến động)                 |
| Sharpe phương sai 0     | lợi nhuận vượt trội không đổi                         | null, ZERO_DENOMINATOR                                              |
| Cuốn chiếu 36 tháng     | 37 mức liên tiếp                                      | đúng 1 cửa sổ hợp lệ nếu không thiếu                                |
| Khoảng trống            | thiếu tháng giữa hai mức hợp lệ                       | không có khoảng lợi nhuận tháng nào đi qua chỗ trống; ghi rõ độ phủ |
| Revision point-in-time  | v1 có từ 10/01, v2 có từ 10/03                        | as_of 01/02 chọn v1                                                 |
| Premium ETF             | thị trường 102, NAV 100 cùng ngày/đơn vị              | +0.02                                                               |
| Trùng lặp               | A: X 60%, Y 40%; B: X 30%, Z 70%                      | trùng lặp đã biết 30%                                               |
| Stress                  | 60% cổ phiếu -30%, 40% tiền mặt 0                     | danh mục -18%, không phải dự báo                                    |
| Bảo toàn trong backtest | tiền mặt 100, giá không đổi, không phí, góp thêm +20  | cuối kỳ 120, lợi nhuận đầu tư 0                                     |
| Chi phí trong backtest  | giá cố định và phí khác 0                             | giá trị cuối kỳ giảm đúng bằng phí; không tính phí hai lần          |
| Backtest EX_POST        | NAV tháng 1/2021 nhập năm 2026, không rõ ngày công bố | chạy được, có cảnh báo `EX_POST_AVAILABILITY`                       |
| Backtest STRICT_PIT     | cùng dữ liệu, ngày quyết định trong năm 2021          | `DATA_INSUFFICIENT`, không tự đổi mode                              |

Tolerance số học mặc định 1e-8 cho fraction trên test vector tổng hợp; phép tính tiền tệ dùng quy ước làm tròn rõ ràng. Kiểm thử thêm: độ chính xác của nguồn, năm nhuận, đổi múi giờ, đổi benchmark, chia tách, thiếu ngày công bố, retry trùng, mẫu số không hợp lệ, lease hết hạn, job bị hủy và holdings không đầy đủ.

### 10.2 Kiểm thử tích hợp và hợp đồng

- File SQLite tạm, ở WAL và với nhiều connection/tiến trình (không dùng `:memory:`), để kiểm tra migration upgrade và khôi phục từ backup, transaction/unique constraint, claim đồng thời, `SQLITE_BUSY`, giữ nguyên giá trị `Decimal`, retry, checkpoint, khôi phục sau restart, as_of và phân trang. Không mock ràng buộc DB.
- Fixture HTTP giả lập provider gồm: thành công, phân trang, 429 kèm Retry-After, timeout, schema thay đổi, dữ liệu một phần, revision, nguồn/đơn vị bị hỏng. Test với provider thật tắt mặc định; chỉ bật ở môi trường được phép.
- Kiểm tra schema MCP bằng contract test phía client; negative test xác thực chặn truy cập task/export giữa các subject và giữa các client có cùng subject; token chỉ có scope chung hoặc thiếu đúng scope `investment:*` bị từ chối ở từng tool; kiểm tra giới hạn đầu vào, định danh nguồn và destination alias bị cấm; từ chối đầu vào không hữu hạn.
- Regression tương thích ngược: 10 tool tài liệu hiện có giữ schema/hành vi; nhập một fixture có kiểm soát qua destination thử nghiệm được duyệt; giữ xử lý tài liệu trùng và status/retry/cancel của task. Không ghi vào Drive của người dùng thật trong CI.
- Kiểm chứng công thức độc lập với phần hiện thực: vector tính tay, cách hiện thực khác hoặc golden result tạo độc lập, kiểm tra căn kỳ. Kiểm tra `STRICT_PIT` không dùng quan sát có `available_at` sau ngày quyết định, và `EX_POST` không dùng quan sát có `period_end` sau ngày quyết định.

### 10.3 Nghiệm thu phi chức năng (mục tiêu ban đầu; đo trên phần cứng của operator)

- Mô phỏng 100 lần retry/restart không tạo quan sát logic trùng hoặc upload lặp lại phần đã thành công; payload chuẩn hóa tương đương phải idempotent.
- Truy vấn có giới hạn cho 20 công cụ x 60 tháng trả về trong 3s p95 trên dataset thử nghiệm/DB cục bộ với connection đã sẵn sàng; một lần đọc chuẩn trong 1s p95, không tính mạng. Gửi tác vụ bất đồng bộ mục tiêu <1s tại máy. Ghi rõ phần cứng/dữ liệu và giá trị đo thật; đây là mục tiêu, không phải hiệu năng đã đo.
- Nạp ít nhất 500k quan sát tổng hợp có cấu trúc vào DB thử nghiệm bằng bộ sinh fixture; kiểm tra index plan và độ phủ; không đưa bản ghi tổng hợp vào production.
- Khi provider ngừng hoạt động, dữ liệu cũ đã xác minh vẫn đọc được và được đánh dấu stale; sync thất bại/một phần kèm lý do để xử lý. Không ảnh hưởng tool tài liệu hiện có.
- Chứng minh khôi phục từ backup trên DB tách biệt. Không có credential trong log/response mẫu; không truy cập chéo người dùng; file database không đọc được từ user khác. Lint, unit/integration/contract test đều đạt.

## 11. Lộ trình triển khai

| Milestone                     | Kết quả bàn giao                                                                                                      | Điều kiện hoàn thành                                                                                                                                                                                        |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M0 — Khảo sát                 | Audit repo, ADR, source registry, dữ liệu mẫu thật cho NAV, benchmark, CPI và risk-free proxy; kiểm tra IdP cấp scope | Baseline test đạt; nguồn, điều khoản và metadata đã xác nhận; quyết định go/no-go theo §11.1; không thay đổi production                                                                                     |
| M1 — Nền tảng                 | SQLite migration cho `investment.db`, 6 bảng M1 (§4.2); script nhập dữ liệu mẫu; kiểm tra scope theo tool             | Nhập dữ liệu mẫu M0 rồi đọc qua `get_fund_history`; nhập lại không tạo bản trùng; revision, as_of, migration/backup; negative test cho scope; regression API cũ                                             |
| M2 — Đồng bộ dữ liệu          | Adapter NAV + benchmark + CPI/lãi suất, sync thủ công có giới hạn, job, chất lượng, monitoring tối thiểu (§9.4)       | Các quỹ đạt go/no-go đã nạp end-to-end bằng dữ liệu thật, đủ ngưỡng §11.1; báo cáo độ phủ first wave kèm bằng chứng chính xác; dataset còn thiếu ghi BLOCKED; idempotency, retry và negative test cho owner |
| M3 — Phân tích                | CAGR, lợi nhuận thực, volatility, MDD/phục hồi, cuốn chiếu, Sharpe/Sortino/alpha/beta/TE/TD, tool MCP so sánh         | Golden test độc lập; chạy được trên dữ liệu thật từ M2 và đối chiếu ít nhất một số liệu công bố khi có; metric thiếu đầu vào trả lý do; các kỳ so sánh được; không ép xếp hạng cả 62 quỹ                    |
| M4 — Holdings và tài sản khác | Holdings/issuer group, giá ETF, vàng, trái phiếu (gồm TCBF)/tiền gửi, exposure                                        | Test snapshot as_of, cơ sở báo giá, phần dư chưa biết, trùng lặp                                                                                                                                            |
| M5 — Backtest và stress       | Backtest và stress test tất định                                                                                      | Bảo toàn hạch toán, khớp lệnh tại phiên hợp lệ kế tiếp, test chi phí/dòng tiền/độ phủ, khả năng tái lập, test cho cả hai `availability_mode`                                                                |
| M6 — Tự động hóa và export    | Scheduler, Prometheus/Grafana và cảnh báo, export đến Drive                                                           | Khóa leader, cảnh báo sẵn sàng, quyền sở hữu tác vụ, export được phép thành công; luồng tài liệu cũ vẫn chạy                                                                                                |
| M7 — Đưa vào vận hành         | Backfill toàn catalog, runbook cho operator, kiểm tra chất lượng dữ liệu và bàn giao                                  | Duyệt thủ công các flag production, hiệu năng đã đo, backup/restore đã xác minh; ma trận nguồn còn thiếu                                                                                                    |

### 11.1 Go/no-go sau M0

Chỉ bắt đầu M1 khi dữ liệu mẫu thật, lấy từ nguồn được phép sử dụng, đạt mọi điều kiện bắt buộc:

| Dữ liệu         | Ngưỡng                                                                      | Nếu không đạt                                                    |
| --------------- | --------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| NAV             | Ít nhất 3 quỹ, mỗi quỹ có ≥37 mức NAV tháng liên tiếp, biết rõ return basis | No-go                                                            |
| CPI             | Phủ cùng khoảng thời gian, dùng chung base hoặc có chuỗi MoM đã xác minh    | No-go                                                            |
| Benchmark       | Ít nhất 1 chỉ số phủ cùng khoảng thời gian, ghi rõ price index hay TRI      | No-go                                                            |
| Risk-free proxy | Phủ cùng khoảng thời gian, biết quy ước lãi suất                            | Vẫn go; Sharpe, alpha, beta và metric dùng risk-free ghi BLOCKED |

Bằng chứng gồm nguồn, điều khoản sử dụng, số kỳ, khoảng thời gian và các kỳ thiếu của từng chuỗi. Dữ liệu giả lập không được tính.

Khi no-go, coding agent dừng và báo operator phần còn thiếu. Operator chọn nguồn khác, mua dữ liệu, thu hẹp phạm vi hoặc dừng dự án; mọi thay đổi ngưỡng phải ghi vào plan trước khi sang M1.

### 11.2 Phạm vi MVP và thứ tự bàn giao

Làm M0→M3 trước, chỉ qua M1 khi đạt go/no-go ở §11.1. Không chờ đủ 62 quỹ mới tạo các metric dùng được đầu tiên. Thêm nguồn dần dần; công bố độ phủ của dataset và đánh dấu phần chưa đầy đủ. M4–M7 cần nghiệm thu riêng; không bật sync tự động khi chưa được phép. Mỗi thay đổi logic dùng một migration và một bộ fixture; không bật feature flag khi operator chưa duyệt.

### 11.3 Script nhập dữ liệu mẫu (M1)

Script trong `scripts/` do operator chạy, không mở qua MCP:

- Nhận file CSV và file metadata khai báo nguồn, điều khoản, mã quỹ, đơn vị, tiền tệ, return basis và ngày công bố nếu có.
- Dùng chung bước chuẩn hóa và kiểm tra với adapter sau này. Ghi `source_artifact` kèm hash. Có `--dry-run`.
- Có dòng lỗi thì từ chối cả file và báo dòng lỗi, vì M1 chưa có `quality_issue`. Nhập lại cùng file không tạo bản trùng.
- Dữ liệu thật nằm trong thư mục `data/` được git bỏ qua. Test chỉ dùng dữ liệu tổng hợp.

### 11.4 Điều kiện bắt đầu từng milestone

| Milestone | Cần có trước khi bắt đầu                                                                                                                                           |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| M0        | Sẵn sàng; operator cung cấp quyền kiểm tra IdP và link ngoài repository                                                                                            |
| M1        | Đạt go/no-go; schema đã đối chiếu với dữ liệu mẫu; IdP cấp được scope `investment:*`; operator duyệt                                                               |
| M2        | M1 nghiệm thu; mỗi dataset đã chọn một nguồn, biết định dạng, quota và điều khoản                                                                                  |
| M3        | M2 nghiệm thu; quy tắc khớp ngày 5 ngày đã đối chiếu với lịch định giá thật                                                                                        |
| M4–M7     | Có plan riêng được duyệt sau MVP. M4 chốt nguồn holdings và giá vàng; M5 chốt quy ước phí/thuế; M6 chốt cách mở rộng Drive adapter, vì adapter hiện chỉ hỗ trợ PDF |

## 12. Quy ước code và bàn giao repository

- Python có type, Pydantic tại ranh giới, dataclass/domain model, dependency injection. Ghi rõ tiền, tỷ lệ và thời điểm định giá. Tránh cấu hình toàn cục có thể thay đổi. Exception theo domain và ánh xạ sang mã MCP ổn định.
- Dùng async cho mạng/I/O, executor/process có kiểm soát cho việc nặng CPU. Dùng lại HTTP client và mở DB session theo unit of work. Ranh giới transaction và xử lý hủy phải rõ ràng.
- Không gọi provider tùy ý theo request; ánh xạ đã kiểm thử nằm trong cấu hình server và mỗi thao tác đều kiểm tra quyền. Log có cấu trúc kèm trace/job/run ID; làm sạch đầu vào.
- Analytics là hàm thuần có tài liệu công thức và đơn vị, không ẩn khoảng thời gian hoặc cơ sở lợi nhuận hard-code. Tăng version công thức khi ngữ nghĩa đổi. Tách dữ liệu gốc, chuẩn hóa, chuẩn và đã tính.
- Migration SQL đánh số theo `PRAGMA user_version` như Document Worker; ghi tài liệu đường nâng cấp, mặc định không có migration phá hủy. Test chạy offline với fixture tổng hợp; test tích hợp với nguồn thật chỉ chạy khi được phép và bật rõ.
- Bàn giao: README cài đặt, env mẫu, template source registry và ánh xạ mẫu, migration, manifest tool MCP/ví dụ schema, ghi chú kiểm chứng nguồn, tài liệu công thức, bộ pytest, runbook (backup/restore, retry, nguồn ngừng hoạt động, xử lý sự cố), changelog và bằng chứng của milestone.
- Không báo hoàn thành khi test/coverage chưa thực sự chạy và chưa có bằng chứng. Nếu provider dữ liệu chưa có, bàn giao hợp đồng adapter và fixture làm tài sản phát triển, nhưng đánh dấu tích hợp BLOCKED cho đến khi nguồn được phép đã kiểm chứng.

## 13. Quyết định mở cho operator (không giả định ngầm)

| Quyết định                           | Đề xuất mặc định                                                                                  |
| ------------------------------------ | ------------------------------------------------------------------------------------------------- |
| Nhà cung cấp/gói dữ liệu             | Ưu tiên nguồn công khai/được phép; chỉ mua giấy phép khi người dùng duyệt                         |
| Triển khai database                  | Đã chốt: SQLite file riêng, xem [ADR-0003](../adr/0003-investment-database.md)                    |
| Cách biểu diễn OAuth scope           | Kiểm tra theo từng tool từ M1; ánh xạ scope vào Keycloak/auth hiện có sau M0, không thay thế      |
| Chế độ dữ liệu của backtest          | `EX_POST` cho danh mục cố định; `STRICT_PIT` bắt buộc khi có tín hiệu (§7.1)                      |
| Risk-free proxy                      | Lợi suất chính phủ ngắn hạn; kiểm chứng lịch sử ngày/tháng và quy ước tính lãi trước khi dùng     |
| Độ dài lịch sử chuỗi                 | Mục tiêu từ 2016 hoặc từ khi thành lập; tối thiểu 36 lợi nhuận tháng quan sát được cho các tỷ số  |
| Nguồn chính thức hay tổng hợp        | Nguồn chính thức là chính; nguồn tổng hợp có giấy phép là dự phòng, ghi rõ nguồn gốc              |
| Số nguồn mỗi dataset trong MVP       | Một nguồn; đối chiếu chéo tự động để sau MVP                                                      |
| Khớp ngày benchmark với NAV          | Cùng ngày hoặc lùi tối đa 5 ngày dương lịch (§6.1); xác nhận sau M0                               |
| Lưu bằng chứng gốc                   | Giữ bằng chứng được phép; operator duyệt thời gian lưu và chính sách truy cập                     |
| CPI theo rổ chi tiêu cá nhân         | Bổ sung sau, tỷ trọng do người dùng chọn, tách khỏi CPI chính thức                                |
| Phí/thuế cho mô phỏng danh mục       | Giả định do người dùng/cấu hình ghi rõ, có ngày hiệu lực; không hard-code quy định thuế hiện hành |
| Lập lịch production                  | Tắt cho đến khi xác minh policy và credential của provider                                        |
| API job hiện có cho tác vụ tài chính | Giữ tên tool tài liệu cũ; thêm tool job tài chính riêng                                           |
| Nơi xuất báo cáo                     | Destination alias đã được phép, không nhận folder ID tùy ý                                        |

## 14. Prompt đầu tiên cho coding agent

Chỉ thực hiện milestone M0 trước khi thay đổi production. Kiểm tra repository và cung cấp: (1) danh mục capability kèm chữ ký chính xác của tool hiện có, (2) ánh xạ đặc tả này vào package và migration hiện tại, (3) rủi ro regression của OAuth/task/Drive hiện tại, (4) ma trận kiểm chứng nguồn ứng viên và các dòng mẫu được phép truy cập hợp pháp cho NAV, benchmark, CPI và risk-free proxy, (5) bằng chứng go/no-go theo §11.1, (6) kết quả kiểm tra IdP và client với scope `investment:*`, (7) kế hoạch triển khai và bằng chứng nghiệm thu cho M1. Nếu no-go, dừng và báo operator. Không tự suy ra endpoint của nguồn, làm lộ secret, tải URL tùy ý, ghi dữ liệu production, bật lịch mới hoặc tạo lịch sử thị trường giả lập. Sau M0, dừng để operator duyệt và chỉnh schema theo dữ liệu mẫu (§11.4). Sau khi M0 được duyệt, triển khai M1 với feature flag mặc định tắt và có test. Chỉ sang milestone tiếp theo khi đã đạt tiêu chí nghiệm thu.

## 15. Tham chiếu và truy vết

- Handoff hiện có: [document-worker-handoff.md](document-worker-handoff.md) (18/12/2026), thiết kế gốc cho luồng PDF và các tool tác vụ tương thích.
- Trạng thái health của MCP worker quan sát ngày 19/12/2026, capability liệt kê ở §0.1; chỉ kiểm tra readiness/capability được công bố, không phải review code triển khai.
- Dataset và báo cáo nghiên cứu ETF mô tả ở §0.1 do operator cung cấp ngoài repository; provider ứng viên ở §3.1 cần nhóm triển khai kiểm chứng. Các bảng lợi nhuận năm trước đây hữu ích để đối chiếu, không thay thế NAV tháng.
- Tài liệu này định nghĩa phương pháp kỹ thuật và quy ước đề xuất, không bảo đảm quyền dùng nguồn, hiệu quả đầu tư, mức sẵn sàng production hoặc cách xử lý pháp lý/thuế. Quy ước công thức tài chính và vector mẫu là đặc tả cần kiểm thử; việc thu thập dữ liệu phải được kiểm chứng độc lập.
