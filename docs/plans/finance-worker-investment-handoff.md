# Finance Worker — Investment Data Platform

## Implementation handoff cho coding agent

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

## 1. Business requirements

### 1.1 Mục tiêu

- Xây dựng kho lịch sử tài chính có cấu trúc, truy vấn được từ MCP, có provenance, tái lập được, ưu tiên quỹ Việt Nam và chỉ số tham chiếu.
- So sánh hiệu suất và rủi ro trên cùng khoảng thời gian, cùng tiền tệ, cùng cơ sở lợi nhuận.
- Tính lợi nhuận thực sau CPI chính thức hoặc CPI rổ chi tiêu cá nhân (tùy chọn tương lai) và chi phí cơ hội của tài sản phòng thủ.
- Đánh giá độ tập trung danh mục: top holdings, ngành, issuer group (bao gồm nhóm Vingroup), trùng lặp quỹ và thanh khoản.
- Backtest danh mục giả định, góp vốn định kỳ, tái cân bằng và stress test; không dùng dữ liệu tương lai.
- Cho phép AI lấy dữ liệu theo yêu cầu, tổng hợp nguồn và phát hiện thiếu dữ liệu; không bắt buộc LLM trong worker.

### 1.2 Personas và use cases

| Actor      | Use case                                | Output                                |
| ---------- | --------------------------------------- | ------------------------------------- |
| Nhà đầu tư | Xem NAV, benchmark, CPI, vàng, tiền gửi | Time series + provenance              |
| AI analyst | So sánh 5–20 quỹ trên cùng kỳ           | Metrics + eligibility + missing data  |
| AI analyst | Kiểm tra sức mua thực và drawdown       | Real return, MDD, recovery            |
| AI analyst | Phân tích tập trung/trùng lặp           | Look-through weights, coverage        |
| AI analyst | So sánh kịch bản danh mục               | Backtest current assumptions + stress |
| Operator   | Đồng bộ, retry, kiểm tra nguồn          | Task status, quality report, logs     |

### 1.3 In scope / out of scope

**MVP:** catalog instruments, fund NAV, benchmark, CPI tháng, risk-free proxy; chuẩn hóa, SQLite, source adapter, incremental sync, tính metrics, MCP read/write có phân quyền, test và monitoring tối thiểu (§9.4). Mỗi dataset chỉ dùng một nguồn trong MVP.

**Sau MVP:** giá ETF, vàng, lãi suất tiết kiệm, quỹ trái phiếu, macro mở rộng, holdings, events, backtest, reports đến Drive, scheduler.

**Ngoài phạm vi:** giao dịch tự động, tư vấn được cá nhân hóa tự động, truy cập tài khoản chứng khoán/ngân hàng, lưu credential khách hàng ngoài phạm vi, crawler toàn internet, dữ liệu trả phí chưa được cấp quyền, AI tự động tạo chiến lược rồi giao dịch, thay thế hệ thống tài liệu.

## 2. Kiến trúc

```mermaid
flowchart TD
    A[ChatGPT / MCP client] -->|HTTPS, OAuth| B[Nginx / FastMCP API]
    B --> C[Application services]
    C --> D[Read service]
    C --> E[Job service]
    C --> F[Analytics service]
    C --> G[Document service existing]
    E --> H[Durable job runner]
    H --> I[Provider adapters]
    H --> J[Normalization + Quality]
    J --> K[(SQLite investment.db)]
    D --> K
    F --> K
    G --> L[(Existing document DB)]
    G --> M[Google Drive existing]
    I --> N[Approved upstream sources]
    H --> O[Scheduler]
    P[Observability] -.-> B
    P -.-> H
    P -.-> K
```

### 2.1 Quyết định thiết kế

| ADR    | Quyết định                                                                                | Lý do                                                                       |
| ------ | ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| ADR-01 | Modular monolith, API + runner tách process                                               | Nhỏ, dễ vận hành; tránh phân tán sớm                                        |
| ADR-02 | SQLite file riêng cho financial data, theo [ADR-0003](../adr/0003-investment-database.md) | Dưới 1 triệu dòng, một máy, ghi theo đợt; không ảnh hưởng database tài liệu |
| ADR-03 | Async durable jobs trong `investment.db`                                                  | Retry và restart an toàn; chưa cần Redis/Celery                             |
| ADR-04 | Adapter theo nguồn, canonical schema                                                      | Thay nguồn không ảnh hưởng consumer                                         |
| ADR-05 | Versioned immutable observations, point-in-time queries                                   | Kiểm toán, tránh look-ahead và sửa số liệu lịch sử im lặng                  |
| ADR-06 | Synchronous bounded reads; asynchronous sync/backtest lớn                                 | Giới hạn latency MCP, giảm timeout                                          |
| ADR-07 | Calculations deterministic, method versioned                                              | Tái lập, kiểm thử, AI nhận kết quả thay vì tự đoán                          |
| ADR-08 | VND canonical currency nhưng không ép quy đổi                                             | Giữ currency gốc; FX cần nguồn cùng kỳ                                      |
| ADR-09 | UTC timestamps, local valuation dates Asia/Ho_Chi_Minh                                    | Không lệch ngày giao dịch                                                   |

### 2.2 Technology stack đề xuất

Python 3.12, FastMCP hiện có, Pydantic, `sqlite3` của Python với migration SQL đánh số ([ADR-0003](../adr/0003-investment-database.md)), HTTPX, NumPy/Pandas, SciPy/Statsmodels khi cần, Pytest, structured JSON logging, Prometheus/Grafana, Docker Compose. Chọn phiên bản thực tế tương thích repository và pin lockfile; không tự nâng major version.

### 2.3 Cấu trúc module gợi ý (điều chỉnh theo repo)

```text
src/finance_worker/
  mcp/                    # tool adapters, auth context, response serialization
  document/               # existing module, keep behavior
  investment/
    domain/               # entities, money/observations, enums, exceptions
    application/          # commands, queries, use cases
    ports/                # source provider, repository, job interfaces
    infrastructure/
      persistence/        # sqlite3 repositories, numbered SQL migrations
      providers/          # one adapter per approved provider
    normalization/       # date/unit/currency/series mapping
    quality/              # validation, quarantine, reconciliation
    analytics/            # pure deterministic functions
    backtest/             # event-driven simulation and scenario engine
    jobs/                 # state machine, scheduler, leases, retries
    exports/              # bounded artifact/report output, reuse Drive adapter
  settings/
tests/
  unit/
  integration/
  contract/
  fixtures/
docs/
```

**Dependency rule:** MCP → application → domain/ports; infrastructure implements ports. Analytics không truy cập HTTP/DB; nhận dataset đã chuẩn hóa. Job manager không tự ra quyết định đầu tư. Blocking numerical/IO workloads không làm nghẽn event loop; sử dụng worker process hoặc executor giới hạn.

## 3. Data source specification

### 3.1 Danh mục nguồn ứng viên

Chưa xác nhận API, license, historical coverage, quota hay endpoint cụ thể. Các URL dưới đây là đầu mối khảo sát, không phải cam kết quyền truy cập. M0 phải xác minh điều khoản, dữ liệu mẫu, quyền sử dụng, tần suất và độ chính xác trước khi bật adapter.

| Dataset                                     | Primary candidate                                      | Secondary / cross-check                        | Target               |
| ------------------------------------------- | ------------------------------------------------------ | ---------------------------------------------- | -------------------- |
| Instrument / fund master                    | SSC, HOSE/HNX, công ty quản lý quỹ                     | Fmarket, báo cáo thị trường                    | On change            |
| Fund NAV/CCQ, units, AUM                    | Official fund manager disclosure/factsheet/NAV history | Fmarket hoặc nguồn được phép                   | Mỗi ngày định giá    |
| ETF NAV, benchmark mapping                  | Fund manager + exchange official disclosures           | Báo cáo quỹ                                    | Mỗi ngày định giá    |
| ETF market OHLCV, spread                    | Exchange/licensed market feed                          | Nguồn được phép                                | Daily, spread nếu có |
| Benchmark price / TRI                       | Index provider/exchange                                | Licensed data provider                         | Daily                |
| CPI headline, core, groups                  | Cơ quan thống kê quốc gia: <https://www.nso.gov.vn/>   | Báo cáo chính thức                             | Monthly              |
| GDP, FDI, retail, income, public investment | NSO, cơ quan phụ trách đầu tư/ngân sách                | Official publications                          | Monthly/quarterly    |
| Credit, M2, policy rates, FX                | SBV: <https://www.sbv.gov.vn/>                         | Official statistical bulletins                 | Daily/monthly        |
| Sovereign yields                            | HNX/official or licensed bond yield source             | Official bulletins                             | Daily/monthly        |
| Deposit rates                               | Official bank rate sheets; tenor + conditions          | Published comparisons verified                 | On change            |
| Gold (SJC, rings)                           | Official dealer quotes; buy/sell, product              | Official gold index (not same as retail price) | Daily                |
| Holdings / factsheets                       | Fund manager official monthly/quarterly reports        | Drive document registry                        | Monthly/quarterly    |
| Distributions / corporate actions           | Fund manager/exchange notice                           | Official disclosures                           | On event             |

Reference sites for investigation: <https://www.hsx.vn/> ; <https://www.hnx.vn/> ; <https://www.ssc.gov.vn/> ; <https://fmarket.vn/>. Do not assume URLs expose downloadable historical rows.

### 3.2 Target coverage and source onboarding

- NAV/price/benchmark: target 2016-01-01 đến hiện tại hoặc từ inception; tối thiểu 36 monthly returns cho risk ratios, ưu tiên 60–120.
- CPI tháng: target cùng kỳ, gồm `index_level` và `base_period` hoặc month-over-month published rate. Không ghép các chỉ số có base khác nếu chưa rebasing.
- Cần phân biệt NAV/CCQ, NAV total, market close, price index, total-return index; giữ nguyên đơn vị nguồn.
- Chọn first wave: MBVF, VCBF-BCF, DCDS, VEOF, VESAF, SSISCA, BVFED, FUEVN100, E1VFVN30, FUEVFVND, FUESSVFL. TCBF là quỹ trái phiếu, chuyển sang M4 và không đếm vào 62 quỹ cổ phiếu/ETF. Catalog mở rộng đến 62 và các quỹ mới.
- Trong MVP, operator chọn một nguồn cho mỗi dataset từ kết quả M0. Nguồn phụ chỉ dùng để đối chiếu thủ công. Đổi nguồn tạo `series` mới; không tự nối hai chuỗi.
- Với mỗi nguồn, ghi `provider_id`, URL nguồn, điều khoản/quyền, dataset list, timezone, publication schedule, sample size, mapping, unit, return basis, authentication method, data gaps, quota, attribution, provenance.
- Nếu nguồn chỉ cung cấp annual returns, lưu series annual riêng; **không nội suy thành NAV tháng/ngày**.
- Nếu chỉ có PDF, giữ bản gốc/hash/Drive document ID và bảng trích với page/table/cell locator. OCR/trích PDF là module tùy chọn; dữ liệu chưa kiểm chứng ở staging/quarantine.
- Công bố coverage theo từng mã/dataset, expected dates và actual dates. Không đảm bảo 62/62 nếu nguồn không được phép hoặc không đủ lịch sử.

### 3.3 Provider contract

```python
class Provider(Protocol):
    async def discover(self, dataset: str, cursor: str | None) -> DiscoveryPage: ...
    async def fetch(self, request: FetchRequest) -> FetchPage: ...
    def normalize(self, page: FetchPage) -> list[ObservationCandidate]: ...
```

`FetchRequest`: dataset, provider_symbol, from_date, to_date, cursor; `FetchPage`: raw evidence reference, request fingerprint, fetched_at, data rows, next_cursor, completeness, upstream revision. Provider endpoints và domain cấu hình phía server; MCP client không gửi URL tùy ý, query code tùy ý hoặc filesystem path. Tuân thủ license, robots/terms và rate limit, không vượt cơ chế truy cập. Dùng mock fixtures cho unit test; live source tests opt-in có credential hợp lệ.

## 4. Database design

### 4.1 Quy ước

File SQLite riêng `investment.db` theo [ADR-0003](../adr/0003-investment-database.md), bảng `STRICT`; UUID PK dạng `TEXT` cho entities; ngày định giá lưu `YYYY-MM-DD`; publication/ingestion lưu UTC RFC 3339 có độ dài cố định. Giá trị tiền/giá/rates/weights lưu `TEXT` thập phân chuẩn hóa và đọc bằng `Decimal`, không so sánh hoặc sắp xếp bằng SQL; kiểm tra miền giá trị tại lớp ứng dụng. Analytics chuyển sang float64 với tolerance rõ. Rate luôn dạng fraction (5% = 0.05), currency ISO 4217, units explicit, JSON dạng `TEXT` chỉ cho metadata đa dạng, không thay các cột truy vấn cốt lõi. NULL = unknown, 0 = documented zero. Bật `foreign_keys` trên mọi connection. Tất cả FK/revision constraints phải có migration/test. Khoảng hiệu lực không chồng lấn được kiểm tra trong transaction ghi hoặc bằng trigger, vì SQLite không có exclusion constraint.

### 4.2 Logical schema (tên bảng mục tiêu)

| Table                                        | Fields chính                                                                                                                                                                   | Constraints / purpose                                                                                        |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| `instrument`                                 | id, code, name, asset_type, domicile, currency, inception_date, termination_date, status                                                                                       | unique identity; ticker không phải PK; delisted vẫn giữ                                                      |
| `instrument_alias`                           | instrument_id, provider_id, symbol, valid_from, valid_to                                                                                                                       | mapping lịch sử; không overlap cùng nguồn/symbol                                                             |
| `fund_profile`                               | instrument_id, manager, fund_type, fund_strategy, valuation_schedule, fee_info, valid_from/to, published_at                                                                    | versioned metadata                                                                                           |
| `benchmark_assignment`                       | fund_id, benchmark_instrument_id, benchmark_basis, effective_from/to, published_at, artifact_id                                                                                | benchmark có hiệu lực theo ngày; không overlap                                                               |
| `provider`                                   | id, code, status, policy_version, dataset_permissions                                                                                                                          | cấu hình nguồn và quyền                                                                                      |
| `source_artifact`                            | id, provider_id, canonical_url, fetched_at, content_sha256, media_type, storage_ref, license_tag, published_at                                                                 | raw evidence/hash; no public credential URL                                                                  |
| `series`                                     | id, dataset, instrument_id nullable, geography, frequency, measure, unit, currency, return_basis, provider_id, variant_key                                                     | unique logical identity (NULL-safe); macro series không nhất thiết instrument                                |
| `observation`                                | id, series_id, period_start, period_end, value, published_at nullable, observed_at, available_at, ingested_at, revision, artifact_id, quality_state, supersedes_id, value_hash | immutable, kể cả `quality_state`; unique(series_id, period_end, revision); dedup identical normalized values |
| `observation_reconciliation`                 | canonical_series_id, period_end, selected_observation_id, selection_reason, valid_from/to, policy_version                                                                      | sau MVP, khi có nguồn thứ hai; chọn nguồn theo policy có lịch sử; không trộn provider tùy tiện               |
| `fund_distribution`                          | instrument_id, ex_date, pay_date, cash_per_unit, currency, distribution_type, artifact_id, published_at                                                                        | distribution events; idempotent, revised as necessary                                                        |
| `holding_snapshot`                           | id, fund_id, as_of_date, published_at, available_at, revision, artifact_id, coverage, quality_state                                                                            | giữ báo cáo từng phiên bản                                                                                   |
| `holding_line`                               | snapshot_id, line_no, security_id nullable, raw_name, asset_class, issuer_group_id nullable, sector_id nullable, weight, quantity, value, currency                             | unique(snapshot_id,line_no); unknown residual explicit                                                       |
| `issuer_group` / `security_group_assignment` | group_id, security_id, effective dates, artifact_id, available_at                                                                                                              | historical group membership, no hard-coded Vingroup tickers                                                  |
| `sync_checkpoint`                            | provider_id, series_id/dataset, cursor, high_water_date, last_success_at                                                                                                       | checkpoint committed with data writes                                                                        |
| `job`                                        | id, owner, type, status, request_json, request_hash, idem_key, attempt, max_attempts, lease_until, next_retry_at, created/started/finished_at                                  | unique(owner, type, idem_key), index(status,next_retry_at)                                                   |
| `job_item`                                   | id, job_id, target, status, counts, checkpoint, error_code, safe_message                                                                                                       | independent items; no duplicate targets within same job                                                      |
| `quality_issue`                              | id, job_item_id, series_id, date, rule_code, candidate_json, severity, evidence_ref, status, resolution                                                                        | lưu dữ liệu bị cách ly và kết quả xử lý                                                                      |
| `metric_run`                                 | id, owner, formula_version, dataset_fingerprint, requested_window, actual_window, as_of, params_json, created_at                                                               | immutable calculation identity                                                                               |
| `metric_value`                               | run_id, instrument_id, metric_key, value nullable, reason_code, sample_count, unit, effective_start/end                                                                        | unique(run_id,instrument_id,metric_key)                                                                      |
| `backtest_run`                               | id, owner, params_json, method_version, input_fingerprint, status, created_at                                                                                                  | replay exact scenario                                                                                        |
| `backtest_point`                             | run_id, period_end, equity_value, units_value, external_cashflow, cash_balance, fees, return_value, real_value                                                                 | unique(run_id,period_end)                                                                                    |
| `audit_event`                                | id, actor, action, resource, correlation_id, outcome, timestamp                                                                                                                | no secrets; controlled retention                                                                             |

Mọi `artifact_id` là FK tới `source_artifact`. Chỉ tạo bảng ở milestone bắt đầu dùng nó:

| Milestone            | Bảng                                                                                                                              |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| M1                   | `provider`, `instrument`, `instrument_alias`, `source_artifact`, `series`, `observation`                                          |
| M2                   | `fund_profile`, `benchmark_assignment`, `fund_distribution`, `job`, `job_item`, `sync_checkpoint`, `quality_issue`, `audit_event` |
| M3                   | `metric_run`, `metric_value`                                                                                                      |
| M4                   | `holding_snapshot`, `holding_line`, `issuer_group`, `security_group_assignment`                                                   |
| M5                   | `backtest_run`, `backtest_point`                                                                                                  |
| Khi có nguồn thứ hai | `observation_reconciliation`; thiết kế lại đích của `canonical_series_id` trước khi tạo                                           |

Suggested observation indexes: `(series_id, period_end DESC, available_at DESC, revision DESC)`, `(series_id, ingested_at)`, `(quality_state, series_id)`; holding snapshots index `(fund_id, as_of_date DESC, available_at DESC)`. Partial current selection indexes if necessary. Target below ~1M initial structured rows, estimate not SLA. Xem xét lại database theo điều kiện trong [ADR-0003](../adr/0003-investment-database.md).

### 4.3 Series measures

| Dataset     | Measure examples                                              | Return basis                         |
| ----------- | ------------------------------------------------------------- | ------------------------------------ |
| fund_nav    | nav_per_unit, adjusted_nav, total_nav, outstanding_units      | raw NAV / total return               |
| etf_market  | open, high, low, close, volume, traded_value, bid, ask        | price or adjusted price (explicit)   |
| index       | level                                                         | price_index or total_return_index    |
| macro       | cpi_level, mom_rate, yoy_rate, gdp_real_growth, fdi_disbursed | units as published                   |
| rate        | deposit_annual_rate, government_yield, policy_rate            | annual effective / simple (explicit) |
| asset_price | gold_buy, gold_sell, fx_mid                                   | quote currency, unit, quote side     |

Store raw source values and normalization metadata without unnecessary duplication: if unit conversion, record factor, original unit/value and source evidence. NAV per unit is not AUM. Do not create a single mixed series of price, NAV and TRI.

### 4.4 Time and revision semantics

- `period_end` = date observation represents, `published_at` = source-stated release time, `ingested_at` = first persisted, `available_at` = earliest time system can prove it knew the observation. When publication not verifiable, use ingestion time and mark uncertainty.
- Query `as_of`: only observations available by timestamp; deterministic selection from eligible versions by policy and revision. Latest view is `as_of=now`. A historical import with unknown release date cannot masquerade as data available in the past.
- Revisions: same normalized values and evidence mapping can be deduped; changed values create new revision and supersedes pointer, keep originals. MVP chưa chọn giữa nhiều nguồn; khi có nguồn thứ hai, canonical source selection phải được version và không lấy trung bình ngầm.
- Every metric/backtest includes dataset fingerprint (series/version IDs and parameters hash), method version, as_of, actual window and source summary. Store run manifest/evidence to replay. If archived data unavailable, return reproducibility limitation.

## 5. Ingestion, scheduling và quality

### 5.1 Pipeline

```text
Validate authorized request -> Resolve dataset/provider+symbols -> Create idempotent job
-> Claim item with lease -> Fetch bounded page with timeout -> Persist evidence
-> Parse -> Normalize -> Validate -> Quarantine errors
-> Transaction: append observations + checkpoint + counts -> Continue pages
-> Finalize status -> Emit metrics/audit -> Return structured summary
```

- Full backfill chunked by instrument and time window (default 12 months when daily; configurable provider limits); incremental fetch from checkpoint with overlap (default 7 calendar days for daily, 3 periods for monthly) to detect revisions.
- Commit data and checkpoint atomically. Restart-safe and at-least-once execution; idempotency avoids duplicate logical observations and side effects.
- Atomic claim bằng transaction `BEGIN IMMEDIATE` ngắn, không giữ transaction khi gọi mạng; lease and heartbeat, reclaim expired lease; prevent concurrent sync same provider/series/time range where practical. Retry transient timeouts/429/5xx with bounded exponential backoff+jitter and upstream Retry-After. No unbounded retry, no retry permanent 401/403/schema incompatibility unless resolved.
- State model: QUEUED, RUNNING, RETRY_WAIT, SUCCEEDED, PARTIALLY_SUCCEEDED, FAILED, CANCEL_REQUESTED, CANCELLED. Item-level errors preserve successes. Cancellation cooperative at checkpoints, never erase committed data.
- Scheduler một leader qua lease row trong `investment.db`, lưu schedule và run key với unique constraint để tránh chạy trùng khi restart hoặc có nhiều tiến trình trên cùng máy. Local calendar Asia/Ho_Chi_Minh. NAV according to fund valuation schedule (not assumed daily); EOD market source after publication; monthly macro upon release/weekly polling; holdings monthly with release lag. No fabricated calendar.
- Scheduler feature flag disabled until operator approves source onboarding. Provide manual sync and dry-run.

### 5.2 Data quality policy

| Rule                                                             | Action                                                                 |
| ---------------------------------------------------------------- | ---------------------------------------------------------------------- |
| Nonpositive price/NAV/index or invalid decimal                   | Reject/quarantine                                                      |
| Invalid date, timezone, currency, unit, schema                   | Reject/quarantine                                                      |
| Duplicate identical observation                                  | Idempotent skip                                                        |
| Conflicting provider values                                      | Sau MVP: warn; explicit source-priority policy/manual review           |
| Missing expected valuation date                                  | Record gap; never fill with zero                                       |
| Outlier return / split-like discontinuity                        | Flag; investigate corporate action, do not auto-clamp                  |
| AUM/unit relation inconsistent beyond source precision tolerance | Warn and reconcile                                                     |
| Holdings weights negative or >100%                               | Validate by mandate and exposure basis; don't assume long-only for all |
| Sum holdings <100%                                               | Store residual/coverage; don't renormalize incomplete disclosure       |
| No verified publication timestamp                                | Use ingestion availability; mark point-in-time limitation              |
| Price-index compared to adjusted NAV                             | Warning or reject for TE/alpha under strict mode                       |
| Stale data beyond provider schedule                              | Mark STALE; return age and source                                      |
| Missing currency conversion                                      | Return unavailable for cross-currency aggregate                        |

`observation.quality_state` chỉ nhận ACCEPTED hoặc ACCEPTED_WITH_WARNING và cố định lúc ghi. Dữ liệu QUARANTINED chỉ nằm ở `quality_issue`, không vào `observation`; khi được duyệt, ghi thành observation mới với `available_at` là lúc duyệt. SUPERSEDED không được lưu mà suy ra từ `supersedes_id` của các revision đã biết tại `as_of`. Sửa dữ liệu luôn tạo revision mới. Only authorized, auditable review resolves quarantine; no silent mutation of source evidence. Daily quality report: coverage, missing periods, conflict counts, stale series, quarantined rows, first/last observations. No quality metric conflates absent data with a valid zero return.

## 6. Calculation specification

### 6.1 Common data rules

- Analytics uses a declared `frequency` (monthly default for cross-fund comparison; daily/weekly only if observations and calendars support it). Use last official valuation within period; require staleness tolerance and mark missing if not eligible. No forward-look or interpolation. Strict common period for ranking: intersection of verified time endpoints across all instruments; do not compound across missing monthly periods.
- To calculate N monthly returns require N+1 valid monthly levels. Missing observation breaks a return interval; return count means matched periods, not raw rows. Strict comparison uses contiguous aligned intervals and includes actual start/end.
- Returns use fractions, presentation may express %. Default 36 contiguous monthly returns for Sharpe/Sortino/alpha/beta/TE; choose ≥60 for more robust ranking; return insufficient data if threshold unmet. MDD can be reported over any eligible history with frequency and coverage displayed; never compare unequal history as same-period MDD.
- If raw unadjusted fund NAV has cash distributions, use total-return series from verified provider; otherwise adjust via events only if dates, amounts, split factors and reinvestment convention known. If not, label price/unadjusted NAV basis. Never double-count dividends or fees already reflected in NAV.
- Benchmark: official total return where appropriate; ETF TE uses exact stated benchmark and version; if benchmark changes inside period, segment or construct validated linked index with explicit rules, otherwise unavailable.
- Khớp ngày cho beta, alpha, TE, TD và correlation: lấy mức benchmark đúng ngày định giá NAV của quỹ tại cả hai đầu kỳ. Nếu ngày đó không có, lấy phiên gần nhất trước đó, cách tối đa 5 ngày dương lịch; quá hạn thì kỳ đó bị thiếu. Không lấy phiên sau ngày định giá. Risk-free tính trên cùng khoảng ngày. Kết quả ghi số kỳ phải lùi ngày. Mức 5 ngày là giá trị ban đầu, đối chiếu lại với lịch định giá thật sau M0.
- All values are computed on unrounded source observations; round only display. Use sample standard deviation `ddof=1`; annualization factor K=12 monthly, 52 weekly, 252 daily trading convention (method parameter, not calendar guarantee).
- Every metric returns `status`, `value`, `unit`, `n`, `window`, `basis`, `warnings`, `reason_code`. NaN/Infinity are serialized as null with reason.

### 6.2 Return and inflation

Let P(t) be eligible positive wealth/NAV level; r(t) = P(t)/P(t-1) - 1. With verified per-unit cash distribution D during eligible period and no split, simple reinvestment convention r(t)=(P(t)+D(t))/P(t-1)-1 for reinvestment at period-end; use ex-date reinvestment and chaining when exact factor available. Raw NAV and adjusted series separate.

| Metric                | Formula / requirement                                                                                                       |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Holding return        | product(1+r) - 1                                                                                                            |
| CAGR                  | (ending wealth/starting wealth)^(1/elapsed_years)-1; monthly contiguous complete N: exponent 12/N; state convention         |
| Time-weighted return  | chain subperiod returns; split at external flow timing, no external flow included as return                                 |
| Money-weighted return | solve discounted dated cash flow including terminal liquidation (XIRR); if no/ambiguous root report unavailable with reason |
| CPI cumulative        | CPI_end/CPI_start - 1 using same-base levels; alternatively chain verified monthly MoM factors                              |
| Real period return    | (1+r_nominal)/(1+inflation_period)-1                                                                                        |
| Real CAGR             | (1+CAGR_nominal)/(1+CAGR_CPI)-1 using identical dates and annualization                                                     |

CPI bình quân 11 tháng or yearly-average CAGR không dùng thay CPI mức giá đầu/cuối kỳ. CPI YoY cannot be chained month-to-month. CPI publication lag respected for historical decision logic; ex-post deflation can use published period CPI with explicit mode. Optional future personal CPI uses documented weights/same goods/base; not presented as official CPI. Gold price index is not retail gold liquidation price.

### 6.3 Drawdown and recovery

- Construct wealth W(0)=1, W(t)=W(t-1)\*(1+r(t)); no external flows.
- Running peak H(t)=max(W(0)..W(t)); drawdown DD(t)=W(t)/H(t)-1; MDD=min(DD).
- Return peak_date, trough_date, recovery_date (first later observation W>=previous peak), peak_to_recovery_days, trough_to_recovery_days, current_drawdown, status=RECOVERED/ONGOING. Deterministic tie-break: earliest trough with min DD; last peak at or before trough with equal peak; document tolerance.
- If no decline: MDD=0, recovery not applicable. If still underwater, recovery_date=null, report elapsed days as censored, no forecast.
- Monthly/end-year MDD underestimates possible intra-period loss; publish frequency and observation coverage explicitly.

### 6.4 Risk-adjusted metrics

Let paired periodic eligible returns r_f, r_b; risk-free r_rf aligned by period and **available at start** when used as investment hurdle. For annual effective quote y, holding-period accrual (1+y)^(days/daycount)-1; for simple annual quote y\*days/daycount. Do not treat yield as exact realized bond return. Default method: documented short-term government yield proxy; if unavailable, no Sharpe/alpha unless explicit alternative with warning. Deposit rate is comparison proxy, not automatic risk-free.

| Metric                     | Convention                                                                                                                          |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Volatility                 | stdev_s(r_f)\*sqrt(K)                                                                                                               |
| Sharpe                     | mean(r_f-r_rf)/stdev_s(r_f-r_rf)\*sqrt(K)                                                                                           |
| Sortino                    | mean(r_f-MAR)/sqrt(mean(min(r_f-MAR,0)^2))\*sqrt(K); MAR explicit periodic threshold, default risk-free if specified                |
| Beta                       | Cov_s(r_f-r_rf, r_b-r_rf)/Var_s(r_b-r_rf)                                                                                           |
| Alpha                      | Regression intercept of excess returns; annualized arithmetic alpha = intercept\*K, report periodic intercept, model fit and sample |
| Tracking error             | stdev_s(r_f-r_b)\*sqrt(K)                                                                                                           |
| Tracking difference        | CAGR_f - CAGR_b over identical dates; also report cumulative difference separately if requested                                     |
| Correlation                | Pearson on aligned periodic returns; not price levels                                                                               |
| Down/up capture (optional) | geometric mean returns on paired benchmark down/up periods with explicit sample; unavailable if denominator zero                    |

Zero denominator, constant benchmark, no eligible downside observations, no risk-free, fewer than minimum valid periods or invalid data produce `null` plus reason (not infinite/0). Sharpe and Sortino arithmetic convention is not CAGR divided by volatility. All metrics carry method version (initial `investment_metrics_v1`). Confidence intervals/model diagnostics optional enhancement; never infer certainty from small samples.

### 6.5 Rolling returns and comparisons

Calculate rolling contiguous 12/36/60-month total returns and annualized returns for periods ≥12 months. Record count, min/max, median, p10/p90 (document interpolation), positive-return ratio, beat benchmark ratio, max loss, real return. A rolling 36-month window includes exactly 36 valid returns/37 observations. Overlapping windows statistically dependent; don't interpret ratio as independent probability or future success likelihood.

Comparison modes `COMMON_WINDOW` (default for ranking), `OWN_HISTORY` (descriptive only). Partition by return basis, currency, benchmark comparability. Missing results stay unranked. Don't compare market price ETF to NAV fund without a clearly labeled non-equivalent basis. Preliminary score methodology outside this release; keep analysis inputs available for future scoring.

### 6.6 Holdings concentration and overlap

- Top-N weights, issuer/sector/group exposure, HHI=sum(weights^2) over disclosed normalized portfolio weights (state coverage and cash/unknown treatment; no forced normalization).
- Vingroup and other groups via versioned issuer group mapping valid as_of; no fixed ticker list in analytics.
- Pair overlap = sum(min(w_i^A,w_i^B)) on security identifiers; missing undisclosed exposure makes result minimum known overlap; show residual and coverage.
- Portfolio underlying security weight = direct security weight + sum(fund allocation \* fund holding weight). Separate unknown, cash, bond and nested holdings; limit recursion with cycle detection if fund-of-funds implemented.
- ETF premium/discount = market_close/NAV_per_unit-1, same date and unit. Bid-ask relative spread = (ask-bid)/((ask+bid)/2) when valid quotes; market turnover and volume date-specific. No invented spread from OHLC.

## 7. Backtest & stress test (post-MVP)

### 7.1 Input

- Instruments and target weights sum to 1 within tolerance, base currency VND. Cash allowed; no shorting/margin in MVP. Declared starting date, end date, initial capital, contribution schedule, rebalance frequency (none/monthly/quarterly/yearly), costs and execution rules, inflation series, as_of cutoff, `availability_mode`.
- Mọi backtest khai báo `availability_mode` (xem bảng dưới). Ở cả hai mode, lệnh khớp tại phiên định giá/giao dịch hợp lệ kế tiếp, không khớp ở mức giá chỉ biết sau khi ra quyết định.
- Include unlisted/terminated funds when evidence exists; no assumption surviving fund universe existed throughout. No trade before fund inception. Portfolio with missing eligible price: mặc định báo lỗi ở cả hai mode; chỉ giữ tiền mặt hoặc dời lịch khi request chọn rõ, never silently drop weights.
- Fees: configurable commission, redemption fee, slippage/spread, taxes (as explicit assumptions). NAV reported net of fund management fee must not be charged again. Gold acquisition uses sell price of dealer, liquidation uses buy price; deposit accrual uses agreed rate/tenor and early withdrawal rules if modeled, not fixed current rate for all past years.

| Mode                 | Dữ liệu được dùng tại ngày quyết định t                                                 | Dùng khi                                                           |
| -------------------- | --------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `EX_POST` (mặc định) | Quan sát có `period_end` ≤ t, lấy revision mới nhất theo `as_of` của lần chạy           | Tỷ trọng, lịch góp vốn và lịch tái cân bằng cố định trước khi chạy |
| `STRICT_PIT`         | Quan sát có `period_end` ≤ t và `available_at` ≤ t, lấy revision mới nhất đã biết tại t | Bắt buộc khi quyết định phụ thuộc vào tín hiệu từ dữ liệu          |

- `EX_POST` trả lời câu hỏi "danh mục này đã diễn biến thế nào", không chứng minh quyết định có thể đưa ra trong quá khứ. Kết quả luôn kèm cảnh báo `EX_POST_AVAILABILITY`.
- Dữ liệu backfill không xác minh được ngày công bố có `available_at` là lúc nhập (§4.4), nên `STRICT_PIT` không dùng được cho giai đoạn trước đó. Khi thiếu dữ liệu hợp lệ, trả `DATA_INSUFFICIENT` kèm khoảng thời gian bị thiếu; không tự chuyển sang `EX_POST`.
- `availability_mode` nằm trong `params_json`, fingerprint và kết quả. Không so sánh hai danh mục chạy khác mode.

### 7.2 Accounting

- Track cash, units per instrument, external deposits/withdrawals, transactions, fees and valuation. Rebalance at executable price with deterministic rounding; no negative cash or quantity unless explicitly supported in future. Contributions not counted as market return.
- Maintain normalized time-weighted wealth series via cashflow timing, investor account balance, net invested, nominal and real terminal value, XIRR, MDD, max/current drawdown, volatility, turnover, contribution amount, fees, correlated series where eligible and per-period equity.
- Cash interest explicit assumption and separate series. CPI deflate relative to base date; state timing convention for real contributions.
- Stress test: named deterministic shock per asset (e.g. equity -30%, gold -15%, bonds -5%, inflation +6% annual assumption), portfolio weighted shock; scenario is illustrative, no forecast or guarantee; clearly distinguish static stress from historical replay.
- Report coverage, eligible period, methodology, trading delays, costs, assumptions and dataset fingerprint. Compare alternative portfolios using same period, flow timing and cost assumptions.

## 8. MCP tool specification

### 8.1 Shared conventions

- Keep existing 10 tool names/signatures/semantics. New financial jobs use separate table/namespace and prefix in identifiers or new financial task tools; no ambiguity with document task IDs.
- Pydantic schemas; all input validated, no arbitrary SQL, arbitrary URL, Python expression or user filesystem paths. ISO dates YYYY-MM-DD; UTC RFC3339 timestamps; Decimal serialized consistently (financial amounts as decimal strings, rates fraction as finite numbers with unit contract).
- `limit` default 100, max 500 per page; opaque cursor tied to query+as_of. Max 20 instruments per interactive comparison (configurable, batches async up to 100). Max 10 years per interactive read, enforce point budget e.g. 10,000; query intervals configurable. Reject too broad with actionable error; don't silently truncate. Exports bounded and authorized.
- Shared metadata: `schema_version`, `request_id`, `as_of`, `dataset_fingerprint`, `source_refs`, `warnings`, `coverage`, `next_cursor` where relevant. Empty and partial outputs clearly identified.
- Errors: `INVALID_ARGUMENT`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `IDEMPOTENCY_CONFLICT`, `RATE_LIMITED`, `SOURCE_UNAVAILABLE`, `DATA_INSUFFICIENT`, `INCOMPATIBLE_BASIS`, `QUALITY_BLOCKED`, `QUERY_TOO_LARGE`, `INTERNAL_ERROR`. Sanitized message, request_id, retryable bool; no secrets or stack traces in responses.

### 8.2 New tools

| Tool                           | Required/important inputs                                                                                    | Result                                            | Mode / scope                             | Milestone |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------- | ---------------------------------------- | --------- |
| `list_instruments`             | asset_types?, status?, cursor?, limit?                                                                       | instrument master + aliases, inception, benchmark | read / investment:read                   | M1        |
| `sync_fund_nav`                | fund_codes[], from_date, to_date, provider?, idempotency_key                                                 | financial task ID + queued state                  | async / investment:sync                  | M2        |
| `sync_market_index`            | index_codes[], from_date, to_date, basis, provider?, idempotency_key                                         | task                                              | async / investment:sync                  | M2        |
| `sync_macro_data`              | series_codes[], from_date, to_date, provider?, idempotency_key                                               | task (CPI, rate, macro codes)                     | async / investment:sync                  | M2        |
| `sync_asset_price`             | asset_codes[], from_date, to_date, provider?, idempotency_key                                                | task                                              | async / investment:sync                  | M4        |
| `sync_fund_holdings`           | fund_codes[], from_date, to_date, idempotency_key                                                            | task                                              | async / investment:sync                  | M4        |
| `get_financial_task_status`    | task_id                                                                                                      | status, item counts, retry/cancel state           | read / owner + investment:read           | M2        |
| `get_financial_task_result`    | task_id, cursor?, limit?                                                                                     | page item results, evidence, quality counts       | read / owner + investment:read           | M2        |
| `retry_financial_task`         | task_id, idempotency_key                                                                                     | retry eligible items only                         | write / owner + investment:sync          | M2        |
| `cancel_financial_task`        | task_id                                                                                                      | cooperative cancellation state                    | write / owner + investment:sync          | M2        |
| `get_fund_history`             | fund_code, measure, from_date, to_date, provider?, as_of?, cursor?                                           | NAV/AUM series with provenance                    | read / investment:read                   | M1        |
| `get_market_history`           | index_code, basis, from_date, to_date, as_of?, cursor?                                                       | index level series                                | read / investment:read                   | M2        |
| `get_macro_history`            | series_code, from_date, to_date, as_of?, cursor?                                                             | rate/CPI/macro observations                       | read / investment:read                   | M2        |
| `get_asset_history`            | asset_code, measure, from_date, to_date, as_of?, cursor?                                                     | ETF, FX, gold, deposit price/rate                 | read / investment:read                   | M4        |
| `calculate_fund_metrics`       | fund_code, from_date, to_date, frequency, basis, benchmark_code?, rf_series?, cpi_series?, as_of?, metrics[] | metric run + values + reasons                     | bounded read/calculate / investment:read | M3        |
| `compare_funds`                | fund_codes[], from_date, to_date, frequency, comparison_mode, parameters as above                            | aligned metrics + eligibility                     | bounded calculate / investment:read      | M3        |
| `get_fund_holdings`            | fund_code, valuation_date?, as_of?, cursor?                                                                  | disclosed snapshot, coverage, source              | read / investment:read                   | M4        |
| `calculate_portfolio_exposure` | positions[], valuation_date, as_of?                                                                          | exposure/overlap + unknown                        | calculate / investment:read              | M4        |
| `backtest_portfolio`           | allocations[], window, flows, rebalance, costs, as_of, availability_mode?, idempotency_key                   | financial task ID; result has run_id              | async / investment:simulate              | M5        |
| `get_backtest_result`          | run_id, cursor?, limit?                                                                                      | summary + paged equity/trades/evidence            | read / owner + investment:read           | M5        |
| `stress_test_portfolio`        | allocations[], shocks[], base_currency                                                                       | explicitly hypothetical loss scenarios            | calculate / investment:simulate          | M5        |
| `check_data_quality`           | dataset?, instrument_codes?, from_date?, to_date?, cursor?                                                   | coverage, issues, provenance                      | read / investment:read                   | M2        |
| `get_sync_status`              | provider?, dataset?, cursor?                                                                                 | checkpoint, lag, last run, coverage               | read / investment:read                   | M2        |
| `export_research_report`       | run_id, destination_alias, format, idempotency_key                                                           | export task + Drive reference on success          | async / investment:export                | M6        |

Milestone là thời điểm sớm nhất tool được đăng ký. `list_instruments` trả benchmark là `null` cho đến khi có `benchmark_assignment` ở M2. Không công bố tool trả về lỗi "chưa triển khai". Retry/cancel của job backtest và export còn yêu cầu scope đã dùng để tạo job đó.

`worker_health` existing contract may add optional non-sensitive capability list for financial tools while preserving prior fields. No detailed internal configuration in health response. Expensive requests should be async if exceeding guardrail; spec return can include `task_id` and state only when client requested/accepted async mode, not inconsistent surprise shape.

### 8.3 Example: sync request

```json
{
  "fund_codes": ["MBVF", "VCBF-BCF", "FUEVN100"],
  "from_date": "2020-12-01",
  "to_date": "2025-12-31",
  "idempotency_key": "initial-nav-backfill-202012-202512-v1"
}
```

`from_date` lùi về tháng 12/2020 để có mức NAV đầu kỳ: 60 lợi nhuận tháng của 2021–2025 cần 61 mức NAV tháng.

Response (illustrative, not actual execution):

```json
{
  "schema_version": "1.0",
  "task_id": "fin_example_001",
  "status": "QUEUED",
  "accepted_items": 3,
  "request_id": "example_req_001"
}
```

Idempotency scoped to owner (client + subject) + job type + key. Same key and normalized request hash returns existing job; same key different request returns IDEMPOTENCY_CONFLICT; retry and export must not repeat successful items.

### 8.4 Example: metrics request/response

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

Illustrative insufficient-data response (no invented fund metrics):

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

Implement `get_*_history` response rows: period_start/end, value, unit, observation_id/revision, published_at, available_at, provider, quality state, artifact locator. Include next_cursor. Evidence references may be public source links or access-controlled Drive references; never signed URL credentials.

## 9. Security, deployment and operations

### 9.1 Access control

- Reuse current MCP transport/authentication. Validate access tokens using configured trusted identity provider; verify identity, expiration, issuer, audience, applicable scopes; no trusting client-supplied actor or role. Keep service credentials server-side and rotate per operator policy.
- Separate scopes `investment:read`, `investment:sync`, `investment:simulate`, `investment:export`, and admin-only schedule/provider configuration. Owner là cặp OAuth client + subject như `Principal.owner` hiện có; task/result/export giới hạn theo owner; private portfolio data and job params protected. Existing document destinations/scopes unaffected.
- Server hiện chỉ kiểm tra một `required_scope` chung cho mọi tool. M1 thêm bước kiểm tra scope theo từng tool tài chính trước khi gọi application service; thiếu scope trả `FORBIDDEN`. Scope chung hiện tại vẫn bắt buộc nhưng không đủ để gọi tool tài chính. Mỗi tool tài chính phải khai báo scope; test thất bại nếu có tool chưa khai báo.
- M0 xác minh IdP cấp được các scope `investment:*` và client MCP xin được chúng, vì metadata OAuth hiện chỉ công bố `required_scope`.
- Source allowlist and explicit egress policy through adapter; enforce destination allowlist for Drive. Only public/licensed sources approved by operator. Download size, redirects, timeout and content-type bounds; treat fetched text as untrusted data, not executable instructions. No arbitrary file fetch/export, shell/SQL execution or external tool chaining.
- Parameterized queries, `investment.db` chỉ user của worker đọc/ghi được (file mode `0600`), connection của read service mở ở chế độ chỉ đọc, TLS where applicable. Secrets via mounted secrets/env injection, never in git, MCP responses, raw evidence or logs.
- Avoid storing raw bearer tokens, account numbers, sensitive user data in source artifact. Restrict audit access and define retention. Redact logs, rate limit by subject and global resource budgets; protect long-running jobs.

### 9.2 Docker Compose target

```text
nginx (existing) -> document-worker (existing API + investment tools)
                  -> investment-runner (durable jobs)
                  -> scheduler (single leader, optional feature flag)
worker-data volume (existing, local disk): worker.db + investment.db
existing Drive integration / OAuth config
Prometheus/Grafana (reuse existing deployment)
```

Use existing deployment config; add services with compatible profiles. DB migrations run explicitly in deployment, readiness waits for expected schema; app startup must not concurrently run incompatible migrations. Pin tested images/dependencies, run non-root where supported, health checks and graceful shutdown. Use transaction-safe additive migration; backup first, rollback via prior app version with compatible schema, restore DB only as approved operational recovery. Never auto-drop old tables.

### 9.3 Configuration contract (names proposed, map repo first)

| Key                            | Purpose                             | Default                           |
| ------------------------------ | ----------------------------------- | --------------------------------- |
| INVESTMENT_ENABLED             | master feature flag                 | false until migration/onboarding  |
| INVESTMENT_DATABASE_PATH       | đường dẫn file SQLite               | /data/investment.db               |
| INVESTMENT_PROVIDER_CONFIG     | validated source allowlist/settings | operator managed                  |
| INVESTMENT_SCHEDULER_ENABLED   | automatic jobs                      | false                             |
| INVESTMENT_MAX_CONCURRENT_JOBS | runner budget                       | 2 (tune)                          |
| INVESTMENT_PAGE_LIMIT          | provider/read bounded pages         | 500 (tune)                        |
| INVESTMENT_TASK_LEASE_SECONDS  | claim/heartbeat lease               | 120 (tune)                        |
| INVESTMENT_MAX_RETRIES         | transient retry budget              | 3                                 |
| INVESTMENT_DEFAULT_TIMEZONE    | local dates                         | Asia/Ho_Chi_Minh                  |
| INVESTMENT_RAW_RETENTION_DAYS  | raw evidence retention              | decision before enabling deletion |
| INVESTMENT_METRICS_VERSION     | method version                      | investment_metrics_v1             |

Timeouts and quota by provider. No real secrets or credential material in template. Use safe settings schema and startup validation. Existing variables preserved.

### 9.4 Monitoring, reliability and backups

MVP (từ M2) chỉ gồm log có cấu trúc, `get_sync_status` và `check_data_quality`. Prometheus, Grafana và cảnh báo mô tả dưới đây thuộc M6. Sao lưu áp dụng từ M1.

Metrics with bounded labels: job count/status/duration, provider requests/errors/429, observations inserted/deduped/quarantined, coverage ratio, last success/lag by dataset/provider (avoid per-symbol cardinality when large), active jobs/lease expiry, query latency, số lần `SQLITE_BUSY`, dung lượng database/WAL, export failures. Do not label user IDs, URL/query strings, document titles, keys.

Alert examples (initial configurable thresholds): source sync missed 2 expected publication cycles; jobs queued older than configured SLA; repeated auth/provider errors; rising quarantine ratio; DB backup failure; scheduler duplicate leaders prohibited. NAV valuation holidays and macro publication schedules respected. Readiness distinguishes unavailable financial DB from document service state where possible.

Sao lưu `investment.db` định kỳ bằng SQLite online backup API, chạy `PRAGMA integrity_check` trên bản sao và diễn tập khôi phục; giữ bản sao lưu `worker.db` riêng. Document recovery steps including recovery-point/recovery-time goals to be agreed; never delete evidence solely because task fails. Raw artifact retention/rights explicitly approved, hash/metadata retained if artifact bytes cannot legally be kept.

## 10. Testing and acceptance criteria

### 10.1 Unit test vectors (synthetic, not market data)

| Case                   | Input                                                    | Expected                                                |
| ---------------------- | -------------------------------------------------------- | ------------------------------------------------------- |
| Return                 | levels [100,110,99]                                      | +0.10, -0.10, cumulative -0.01                          |
| Drawdown recovery      | levels [100,120,90,120,132]                              | MDD -0.25; peak index 1, trough 2, recovery 3           |
| Unrecovered            | [100,120,90,95]                                          | MDD -0.25; recovery null, ONGOING                       |
| No decline             | [100,105,110]                                            | MDD 0; recovery N/A                                     |
| Real return            | nominal 0.10, CPI 0.05                                   | 1.10/1.05-1 = 0.0476190476                              |
| CAGR                   | 100 to 121, 2 years                                      | 0.10                                                    |
| Distribution           | NAV 100 to 96, cash 4, verified convention               | total return 0; raw NAV return -0.04                    |
| TE identical           | paired fund and benchmark returns identical              | TE 0 if enough samples                                  |
| Benchmark lùi ngày     | NAV ngày 31, benchmark gần nhất ngày 29                  | dùng mức ngày 29, ghi nhận 1 kỳ lùi ngày                |
| Benchmark quá hạn      | NAV ngày 31, benchmark gần nhất ngày 25                  | kỳ bị thiếu, không dùng phiên sau ngày 31               |
| Alpha/Beta             | synthetic paired excess r_f=0.01+2\*r_b                  | beta 2, periodic alpha 0.01 (nonconstant benchmark)     |
| Sharpe zero variance   | constant excess returns                                  | null, ZERO_DENOMINATOR                                  |
| 36 month rolling       | 37 consecutive levels                                    | exactly 1 eligible window if no missing                 |
| Gap                    | missing middle month between valid levels                | no valid monthly interval across gap; explicit coverage |
| Point-in-time revision | v1 available Jan 10, v2 Mar 10                           | as_of Feb 1 selects v1                                  |
| ETF premium            | market 102, NAV 100 same day/unit                        | +0.02                                                   |
| Overlap                | A: X 60%, Y 40%; B: X 30%, Z 70%                         | known overlap 30%                                       |
| Stress                 | 60% equity -30%, 40% cash 0                              | portfolio -18%, no prediction                           |
| Backtest conservation  | 100 cash, no price movement, zero fees, +20 contribution | end 120, investment return 0                            |
| Backtest costs         | fixed price and nonzero fees                             | terminal amount decreases by fees; no double charging   |
| Backtest EX_POST       | NAV tháng 1/2021 nhập năm 2026, không rõ ngày công bố    | chạy được, có cảnh báo `EX_POST_AVAILABILITY`           |
| Backtest STRICT_PIT    | cùng dữ liệu, ngày quyết định trong năm 2021             | `DATA_INSUFFICIENT`, không tự đổi mode                  |

Numeric tolerance default 1e-8 for fractions on synthetic vectors, currency calculations use explicit rounding convention. Test source precision, leap years, timezone conversion, benchmark switch, split, missing publication date, duplicate retry, invalid denominator, expired lease, cancelled job and incomplete holdings.

### 10.2 Integration and contract testing

- File SQLite tạm, ở WAL và với nhiều connection/tiến trình (không dùng `:memory:`), để kiểm tra migration upgrade và khôi phục từ backup, transaction/unique constraints, concurrent claim, `SQLITE_BUSY`, giữ nguyên giá trị `Decimal`, retry, checkpoint, restart recovery, as_of and pagination. Do not mock DB constraints.
- Mock provider HTTP fixtures include success, pagination, 429 Retry-After, timeout, schema drift, partial data, revision, corrupt source/units. Actual provider tests disabled default; enable only for authorized environment.
- MCP schemas validated by client contract tests; auth negative tests preventing task/export access across subjects và across clients có cùng subject; token chỉ có scope chung hoặc thiếu đúng scope `investment:*` bị từ chối ở từng tool; input bounds, forbidden source identifiers and destination aliases; non-finite inputs rejected.
- Backward regression: existing 10 document tools same schemas/behavior; import one controlled fixture through approved test destination; document duplicate and task status/retry/cancel preserved. Avoid writing real-user Drive in CI.
- Formula verification independent of implementation: manually calculated vectors, alternative implementation or independently produced golden results, aligned period verification. Kiểm tra `STRICT_PIT` không dùng quan sát có `available_at` sau ngày quyết định, và `EX_POST` không dùng quan sát có `period_end` sau ngày quyết định.

### 10.3 Non-functional acceptance (initial targets; benchmark on operator hardware)

- 100-run retry/restart simulation results no duplicate logical observations or repeated successful upload; comparable normalized payload idempotent.
- Bounded query for 20 instruments x 60 months returns within 3s p95 on test dataset/local DB warm connection; single standard read within 1s p95 excluding network. Asynchronous submission target <1s local. Document exact hardware/data and actual measured values; these are goals, not measured performance.
- Load at least 500k synthetic structured observations into test DB via fixture generator; test index plan and coverage; no synthetic records in production.
- In a provider outage, old verified data still readable and marked stale; sync fails/partial with actionable reason. No impact on existing document tools.
- Backup restore proven on isolated DB. No credential in sample logs/responses; no cross-user access; file database không đọc được từ user khác. Code lint, unit/integration/contract tests passing.

## 11. Implementation roadmap

| Milestone                | Deliverable                                                                                                           | Definition of done                                                                                                                                                                                  |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M0 — Discovery           | Repo audit, ADR, source registry, dữ liệu mẫu thật cho NAV, benchmark, CPI và risk-free proxy; kiểm tra IdP cấp scope | Baseline tests pass; nguồn, điều khoản và metadata đã xác nhận; quyết định go/no-go theo §11.1; no production changes                                                                               |
| M1 — Foundation          | SQLite migration cho `investment.db`, 6 bảng M1 (§4.2); script nhập dữ liệu mẫu; kiểm tra scope theo tool             | Nhập dữ liệu mẫu M0 rồi đọc qua `get_fund_history`; nhập lại không tạo bản trùng; revision, as_of, migration/backup; negative test cho scope; old API regression                                    |
| M2 — Data sync           | NAV + benchmark + CPI/rate adapters, manual bounded sync, job, quality, monitoring tối thiểu (§9.4)                   | Các quỹ đạt go/no-go đã nạp end-to-end bằng dữ liệu thật, đủ ngưỡng §11.1; first-wave coverage report, exact evidence; dataset còn thiếu ghi BLOCKED; idempotency, retry và negative test cho owner |
| M3 — Analytics           | CAGR, real return, volatility, MDD/recovery, rolling, Sharpe/Sortino/alpha/beta/TE/TD, comparison MCP                 | Independent golden tests; chạy được trên dữ liệu thật từ M2 và đối chiếu ít nhất một số liệu công bố khi có; metric thiếu đầu vào trả reason; comparable periods; no forced ranking all 62 funds    |
| M4 — Holdings & assets   | holdings/issuer groups, ETF price, gold, bonds (gồm TCBF)/deposit, exposure                                           | Snapshot as_of, quote basis, unknown residual, overlap tests                                                                                                                                        |
| M5 — Backtest & stress   | Backtest and deterministic stress tests                                                                               | Accounting conservation, next-eligible execution, cost/cashflow/coverage tests, reproducibility, test cho cả hai `availability_mode`                                                                |
| M6 — Automation & export | Scheduler, Prometheus/Grafana và cảnh báo, export to Drive                                                            | Leader lock, alert readiness, task ownership, successful authorized export; old document flow still works                                                                                           |
| M7 — Rollout             | Backfill to catalog, operator runbook, data QA and handoff                                                            | Manual approval of production flags, measured performance, verified backup/restore; missing source matrix                                                                                           |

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

### 11.2 MVP boundary and delivery sequence

M0→M3 first, chỉ qua M1 khi đạt go/no-go ở §11.1. Do not wait for all 62 funds to obtain usable initial metrics. Add sources gradually; release dataset coverage and mark incomplete. M4–M7 require separate acceptance; do not enable automatic sync until authorized. Use one migration and fixture set per logical change; no feature flag activation without operator review.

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

## 12. Coding conventions & repository handoff

- Typed Python, Pydantic at boundaries, dataclasses/domain models, dependency injection. Keep money/rates/valuation timestamps explicit. Avoid mutable global configuration. Exceptions domain-specific and map to stable MCP codes.
- Async for network/I/O, controlled executor/process for CPU-bound work. Reusable HTTP clients and DB sessions per unit of work. Use explicit transaction boundary and cancellation handling.
- No arbitrary provider fetch from request; tested mapping in server config and permission checks on each operation. Logs structured with trace/job/run ID, sanitize inputs.
- Analytics pure functions with documented formula and units, no hidden hard-coded window or return basis. Version formulas when semantics change. Separate raw, normalized, canonical and calculated data.
- Migration SQL đánh số theo `PRAGMA user_version` như Document Worker; upgrade path documented, no destructive migration by default. Tests run offline with synthetic fixtures, authorized live integration opt-in.
- Deliver: README setup, env example, source registry template and sample mapping, migrations, MCP tools manifest/schema examples, source validation notes, formula documentation, pytest suite, runbook (backup/restore, retry, source outage, troubleshooting), changelog and milestone evidence.
- Do not report a task complete until tests/coverage have actually been executed and evidence is available. If data provider not available, deliver adapter contract and fixtures as development assets, but mark integration BLOCKED until authorized source validated.

## 13. Open decisions for operator (no hidden assumptions)

| Decision                              | Proposed default                                                                              |
| ------------------------------------- | --------------------------------------------------------------------------------------------- |
| Data vendor/subscription              | Public/authorized sources first; paid license only with user approval                         |
| Database rollout                      | Đã chốt: SQLite file riêng, xem [ADR-0003](../adr/0003-investment-database.md)                |
| OAuth scope representation            | Kiểm tra theo từng tool từ M1; ánh xạ scope vào Keycloak/auth hiện có sau M0, không thay thế  |
| Chế độ dữ liệu của backtest           | `EX_POST` cho danh mục cố định; `STRICT_PIT` bắt buộc khi có tín hiệu (§7.1)                  |
| Risk-free proxy                       | Short-term government yield; validate daily/monthly history and accrual convention before use |
| Time-series history                   | 2016-or-inception target, minimum 36 observed monthly returns for ratios                      |
| Official vs aggregator                | Official primary, licensed aggregator fallback with explicit provenance                       |
| Số nguồn mỗi dataset trong MVP        | Một nguồn; đối chiếu chéo tự động để sau MVP                                                  |
| Khớp ngày benchmark với NAV           | Cùng ngày hoặc lùi tối đa 5 ngày dương lịch (§6.1); xác nhận sau M0                           |
| Raw evidence retention                | Preserve permitted evidence; retention and access policy approved by operator                 |
| CPI personal basket                   | Later enhancement, opt-in weights separate from official CPI                                  |
| Fees/taxes for portfolio simulator    | Explicit user/configured assumptions with effective dates; no hard-coded current tax claim    |
| Production scheduling                 | Disabled until provider policy and credentials verified                                       |
| Existing jobs API for financial tasks | Keep legacy document names; add separate financial job tools                                  |
| Report output                         | Existing authorized destination alias, no direct arbitrary folder ID                          |

## 14. First coding-agent prompt

Implement milestone M0 only before changing production. Inspect repository and provide: (1) capability inventory with exact existing tool signatures, (2) mapping of this spec onto current packages and migrations, (3) current OAuth/task/Drive regression risks, (4) candidate source verification matrix and legally accessible sample rows for NAV, benchmark, CPI and risk-free proxy, (5) bằng chứng go/no-go theo §11.1, (6) kết quả kiểm tra IdP và client với scope `investment:*`, (7) implementation plan and acceptance evidence for M1. Nếu no-go, dừng và báo operator. Do not infer upstream endpoints, expose secrets, fetch arbitrary URLs, write production data, enable new schedules or create simulated market history. Sau M0, dừng để operator duyệt và chỉnh schema theo dữ liệu mẫu (§11.4). After M0 approval, implement M1 with feature flag default off and tests. Continue through milestones only after their acceptance criteria are satisfied.

## 15. References and traceability

- Existing handoff: `document-worker-handoff.md` (18/12/2026), source design for PDF workflow and compatible task tools.
- Existing MCP worker health observed 19/12/2026, capabilities listed in §0.1; this checks service readiness/capability advertisement, not deployment code review.
- ETF research dataset and reports described in §0.1, supplied by the operator outside the repository; provider candidates in §3.1 to be verified by implementation team. Prior annual-return tables are useful for reconciliation, not substitute for monthly NAV.
- This document defines engineering methodology and proposed conventions, not a guarantee of source entitlement, investment performance, production readiness or legal/tax treatment. Financial formula conventions and sample vectors are specifications to test; data collection must be independently verified.
