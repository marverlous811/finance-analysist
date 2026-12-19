# ADR-0003: Dùng SQLite cho dữ liệu đầu tư

## Trạng thái

accepted

## Bối cảnh

[Kế hoạch Finance Worker](../plans/finance-worker-investment-handoff.md) cần lưu
NAV, benchmark, CPI và lãi suất kèm nguồn gốc, revision và truy vấn theo thời
điểm `as_of`. Plan ban đầu đề xuất PostgreSQL.

Quy mô dự kiến dưới 1 triệu dòng. Riêng NAV của 62 quỹ trong 10 năm khoảng
155.000 dòng. Hệ thống chạy trên một máy, ít người dùng, đọc nhiều và ghi theo
đợt. Document Worker đã dùng SQLite với WAL, migration SQL đánh số và quy trình
sao lưu.

## Phương án

- **SQLite, file riêng:** không thêm dịch vụ phải vận hành và dùng lại quy ước
  của repo. Mỗi thời điểm chỉ có một writer, mọi tiến trình phải cùng máy và
  không có kiểu thập phân chính xác.
- **PostgreSQL:** có nhiều writer, truy cập qua mạng, `NUMERIC` và role. Cần thêm
  container, secret, sao lưu và nâng cấp riêng.
- **Database chuyên cho time series:** phù hợp khi ghi liên tục với lượng rất
  lớn. Quy mô hiện tại chưa cần, trong khi bài toán chính là quan hệ, revision
  và nguồn gốc dữ liệu.

## Quyết định ngày 2026-12-19

Dùng SQLite cho dữ liệu đầu tư, với các ràng buộc sau:

- **File:** dùng `/data/investment.db`, tách khỏi `/data/worker.db`. Đặt trên ổ
  đĩa cục bộ, không đặt trên network filesystem.
- **Truy cập:** dùng module `sqlite3` và migration SQL đánh số theo
  `PRAGMA user_version` như Document Worker. Không thêm SQLAlchemy hoặc Alembic.
  SQL chỉ nằm trong lớp repository.
- **Ghi đồng thời:** bật WAL, `foreign_keys` và busy timeout. Transaction ghi bắt
  đầu bằng `BEGIN IMMEDIATE`, giữ ngắn và không bao quanh lời gọi mạng.
- **Số thập phân:** bảng dùng `STRICT`. Giá, NAV, tiền, tỷ lệ và tỷ trọng lưu
  `TEXT` dạng thập phân chuẩn hóa, đọc bằng `Decimal`. Không so sánh hoặc sắp
  xếp các cột này bằng SQL, vì SQL sẽ so sánh theo chuỗi.
- **Thời gian:** ngày lưu `YYYY-MM-DD`. Thời điểm lưu UTC theo một định dạng
  RFC 3339 có độ dài cố định, để thứ tự chuỗi trùng thứ tự thời gian.
- **Tác vụ:** job, checkpoint và observation nằm cùng file để commit trong một
  transaction. Không cần transaction chung với `worker.db`.

## Điều kiện xem xét lại

Viết ADR mới nếu xảy ra một trong các trường hợp sau:

- API và runner cần chạy trên nhiều máy.
- Lỗi `SQLITE_BUSY` vẫn lặp lại sau khi đã rút ngắn transaction và điều chỉnh
  timeout.
- Công cụ BI hoặc dịch vụ khác cần truy cập database qua mạng.
- Cần lưu dữ liệu intraday hoặc tick.

## Tham chiếu

- [SQLite Write-Ahead Logging](https://www.sqlite.org/wal.html)
- [SQLite qua mạng](https://www.sqlite.org/useovernet.html)
- [Kiểu dữ liệu trong SQLite](https://www.sqlite.org/datatype3.html)
- [Bảng STRICT](https://www.sqlite.org/stricttables.html)
