# M0: Khảo sát nguồn dữ liệu đầu tư

**Ngày khảo sát:** 19/12/2026
**Trạng thái:** NO-GO để chuyển M1. Nguồn sơ cấp cho thấy metadata/chuỗi được công bố, nhưng hiện chưa có license, điều khoản hoặc CSV được phép sử dụng đã xác minh, cũng chưa đếm được coverage NAV/benchmark trên cửa sổ chung. Có thể mở lại gate bằng dữ liệu mẫu CSV được cấp quyền, không bắt buộc phải có API ở M0. Công khai không đồng nghĩa được quyền ingest hoặc tái phân phối.

## Tiêu chí và tóm tắt kết quả

M0 cần ít nhất 37 kỳ tháng liên tiếp cho 3 quỹ, cùng cửa sổ CPI hợp lệ và một benchmark chung có price/TRI basis tương thích theo §11.1. Hiện chưa kiểm chứng sample/CSV được cấp quyền, nên **0/3 quỹ đã đạt** coverage+rights; **0 benchmark đã đạt** coverage+rights trên cửa sổ NAV. Đây là số lượng được kiểm chứng, không phải khẳng định nguồn không có dữ liệu. Gate là để chuyển M1, không phải kết luận các nguồn không thể cấp file.

Không lưu dữ liệu thô hay sample rows trong repo: chưa có giấy phép cho việc trích và lưu mẫu. Không suy đoán API/endpoint từ giao diện; chưa xác minh quota, authentication, giới hạn tải, lịch correction, hay điều khoản thu thập máy.

## NAV quỹ

| Nguồn | Bằng chứng chính thức | Coverage và mapping | Đánh giá |
| --- | --- | --- | --- |
| Dragon Capital, [bảng giá chứng chỉ quỹ](https://dautu.dragoncapital.com.vn/bang-gia-chung-chi-quy) | Trang nêu lịch sử NAV theo ngày và chọn được DCDS, DCDE, DCBA, DCBF, DCIP, E1VFVN30, FUEVFVND, FUEDCMID. NAV/CCQ được ngân hàng giám sát xác nhận sau mỗi kỳ định giá. | Đây là điểm khởi đầu phù hợp cho ba ứng viên DCDS, E1VFVN30, FUEVFVND cùng nhà cung cấp. Đại lượng hiển thị là NAV/CCQ (VND/CCQ), không phải tổng NAV; mỗi quỹ có lịch định giá riêng. Nội dung công khai không chứng minh được 37 ngày cuối tháng liên tiếp trên từng mã, định dạng export ổn định, hoặc quyền thu thập/tái sử dụng. | Chưa đạt gate. Xin xác nhận quyền và file/API lịch sử chính thức; kiểm tra coverage bằng dữ liệu được phép trước khi chọn adapter. Không coi sự hiện diện của selector là bằng chứng coverage. |
| Dragon Capital, [DCDS](https://dautu.dragoncapital.com.vn/dcds) | Trang mô tả DCDS hoạt động từ 2004, biểu đồ NAV/CCQ 5 năm và thay đổi NAV/CCQ 5 năm. | Năm năm trên biểu đồ không tương đương đã đếm 37 kỳ tháng. Chưa có chứng cứ về phương pháp lấy điểm tháng, ngày công bố lịch sử, phân phối tiền mặt hoặc chuỗi total return. | Không sử dụng hiệu suất biểu đồ làm chuỗi dữ liệu. Chưa khẳng định total-return basis. |
| VinaCapital, [VEOF](https://wm.vinacapital.com/investment-solutions/onshore-funds/veof/) | Trang chính thức có mục “Daily NAV”. | Xác nhận công bố NAV mới nhất, không chứng minh 37 điểm tháng, lịch sử tải được hay quyền reuse. | Chưa đạt gate. |

**Đơn vị và basis đề xuất nếu được cấp phép:** fund code chính thức → `instrument_code`; `nav_per_unit`; currency VND; unit VND/CCQ; ngày định giá theo nguồn, timezone Asia/Ho_Chi_Minh. Giữ tần suất gốc, sau đó chọn mức hợp lệ cuối kỳ theo quy tắc được duyệt. Gắn `NAV_UNADJUSTED`/basis chưa rõ đến khi xác minh distributions và corporate actions; không tự gắn `TOTAL_RETURN`.

**ETF:** E1VFVN30 và FUEVFVND xuất hiện trong cùng bảng Dragon Capital nhưng vẫn là NAV/CCQ quỹ; không nhầm với giá giao dịch trên HOSE. NAV và market price là hai series khác nhau. Cần ngày định giá/phiên, đơn vị, currency, basis và benchmark assignment được xác nhận riêng.

**Quyền/attribution:** Trang của công ty quản lý quỹ xác nhận nhà phát hành dữ liệu, không xác nhận license cho crawling, lưu lịch sử, tạo dẫn xuất hoặc phân phối. Trước khi ingest cần xác minh quyền theo điều khoản/giấy phép áp dụng hoặc văn bản xác nhận. Khi được phép, attribution tối thiểu gồm Dragon Capital/VinaCapital, tên và mã quỹ, URL nguồn, ngày truy cập và ngày định giá. Attribution không thay giấy phép.

## CPI

Nguồn sơ cấp: [NSO PX-Web, bảng V11.02](https://pxweb.nso.gov.vn/pxweb/vi/Ch%E1%BB%89%20s%E1%BB%91%20gi%C3%A1/Ch%E1%BB%89%20s%E1%BB%91%20gi%C3%A1/V11.02.px/?rxid=4b6d30d8-ab06-4829-bf23-1b25f0ab66bb); và [Niên giám thống kê tóm tắt 2024, bảng Monthly consumer price index](https://www.nso.gov.vn/wp-content/uploads/2026/01/Nien-giam-tom-tat-2024.pdf#page=426). Bảng niên giám nêu thay đổi tháng trước = 100 theo các tháng và các năm 2020–2024. Đây là hệ số CPI MoM, không phải mức CPI cùng base. Có thể nối bằng tích các tỷ số MoM nếu kiểm tra đầy đủ từng tháng, giữ công thức và provenance; không dùng CPI YoY nối thay mức.

Metadata bảng PX-Web (URL metadata có tham số `rxid=4b6d30d8-ab06-4829-bf23-1b25f0ab66bb`) ghi 24 lựa chọn năm × 12 tháng, đơn vị `%`, trạng thái “Thống kê chính thức: Không”, “Bản quyền: Không”, cập nhật 21/08/2026. Đây là metadata của kho bảng, không phải công bố chính thức NSO; số lựa chọn không chứng minh đủ ô dữ liệu, mốc tháng liên tiếp hay quyền ingest/reuse. Trang PX-Web không truy cập được trong lần khảo sát để đối chiếu metadata trực tiếp hoặc chạy truy vấn. Vì vậy không ghi coverage bao phủ cửa sổ quỹ; không tạo sample rows. Đơn vị cần lưu rõ theo metadata bảng (index/relative index; không đoán từ tên bảng), chuẩn hóa MoM thành fraction sau khi xác minh đơn vị. Dùng NSO, mã bảng, truy vấn/selection được phép, ngày phát hành/thu thập và attribution.

NSO là nguồn sơ cấp công khai; chưa xác minh điều khoản cho ingest tự động/tái sử dụng trong dịch vụ. Cần rà soát terms hoặc xin xác nhận trước khi lưu. CPI chưa đủ điều kiện sản xuất cho tới khi kiểm tra được dữ liệu đầy đủ và quyền sử dụng.

## Benchmark

HOSE là nguồn sơ cấp cho chỉ số HOSE. Các đầu mối đã rà:

- [HOSE, Quy tắc chỉ số VNAllshare v4.1 (Quyết định 739)](https://staticfile.hsx.vn/Uploads/UploadDocuments/2500742/20260929_QD739_SGDHCM_QTCS%20QUY%20MO%20VNALLSHARE.pdf) — tài liệu phương pháp luận, không phải chuỗi lịch sử mức chỉ số. Không gán VNAllshare cho quỹ nào khi chưa có mapping chính thức.
- [HOSE, factsheet tiếng Việt tháng 10/2026](https://staticfile.hsx.vn/Uploads/UploadDocuments/2504809/Form_Factsheet_MCIndices_VN_T10.2026.pdf#page=2) — trang VNAllshare/VNAllshareTRI nêu VNAllshare có dạng price index và total-return index; VNAllshareTRI tính cuối ngày, đơn vị VND. Trang tiếp theo [VN30/VN30TRI](https://staticfile.hsx.vn/Uploads/UploadDocuments/2504809/Form_Factsheet_MCIndices_VN_T10.2026.pdf#page=3) cùng ngày dữ liệu 30/09/2026. Factsheet nêu thương hiệu chỉ số là sở hữu độc quyền HOSE và việc dùng chỉ số để tạo sản phẩm liên quan cần chấp thuận. Performance/chart không phải full monthly observations hay bằng chứng reuse chuỗi lịch sử.
- [HOSE, biểu giá dịch vụ thông tin](https://staticfile.hsx.vn/Uploads/UploadDocuments/2406142/Bieu%20gia%20dich%20vu%20cung%20cap%20tin.pdf#page=2) phân biệt mục đích display/non-display, các gói Market Data Feed/HOSE Index Feed và Webservice (API của HOSE); là bằng chứng có các dịch vụ cấp phép, không phải bằng chứng repo đã có quyền. Không dùng giá biểu phí làm căn cứ coverage hoặc giả định một điều khoản/license cụ thể đã được ký.
- [HOSE, Báo cáo thường niên 2021](https://staticfile.hsx.vn/Uploads/UploadDocuments/1641899/Bao%20cao%20thuong%20nien%202021.pdf) xác nhận các mốc VN-Index, nhưng báo cáo năm không phải chuỗi mức hằng ngày/tháng có thể kiểm đếm.

Phải phân biệt price index với total-return index. Không tự xem VN-Index/VN30 là total return; không ghép price index với NAV điều chỉnh. VNAllshareTRI có mô tả rõ là total-return và EOD; vẫn cần chuỗi mức cụ thể, phạm vi, quyền cấp phép và benchmark assignment chính thức của quỹ trước khi dùng. HOSE công bố dịch vụ cung cấp thông tin qua Webservice/API và HOSE Index Feed trong biểu giá. M0 chưa có hợp đồng/endpoint/docs/feed được cấp cho dự án; auth/quota/correction của hợp đồng cụ thể chưa kiểm. API là tùy chọn cho adapter ở milestone sau, không phải điều kiện thay thế CSV được cấp quyền ở M0. **BLOCKED:** alpha, beta, tracking error/difference và capture chưa nghiệm thu được do thiếu benchmark được phép, mapping và cùng cửa sổ. Benchmark có giá trị tham chiếu công khai trong factsheet không đồng nghĩa được quyền lưu/reuse time series.

### Đầu mối benchmark chưa đạt gate

[HNX, hướng dẫn dịch vụ thông tin](https://www.upboard.hnx.vn/vi-vn/dich-vu-cctt/huong-dan-yeu-cau-ky-thuat-sgtc.html) liệt kê dữ liệu chỉ số trái phiếu và Yield Curve trong sản phẩm dữ liệu; [HNX, trang Bond Index](https://www.hnx.vn/en-gb/trai-phieu/tong-quan-chi-so-trai-phieu.html) nêu chỉ số trái phiếu Chính phủ. Đây là ứng viên sơ cấp cần khảo sát tiếp, chưa đếm chuỗi monthly, chưa xác minh license/reuse hay basis, do đó không tính vào benchmark đạt gate.

## Risk-free / proxy phòng thủ

[NHNN, Diễn biến lãi suất tháng 5/2025](https://sbv.gov.vn/documents/d/sbv_portal/lai-suat-thang-5-2025-2-.pdf?download=true) công bố dải lãi suất tiền gửi VND bình quân theo nhóm kỳ hạn và dải lãi suất cho vay. Đây không phải một rate risk-free duy nhất hay lãi suất tiền gửi thực tế của một sản phẩm, và tài liệu đơn lẻ không chứng minh chuỗi 37 tháng. Không lấy midpoint dải hoặc lãi suất hiện hành làm chuỗi quá khứ.

Chưa xác minh chuỗi lợi suất TPCP hay proxy tiền gửi hợp lệ, đủ kỳ và có quyền reuse. **BLOCKED:** beta/alpha và tracking error/difference/capture đang blocked vì thiếu benchmark (xem trên); Sharpe và Jensen alpha cần risk-free cùng khoảng ngày; Sortino bị blocked chỉ khi downside target/MAR được chọn là risk-free (với MAR khác vẫn cần định nghĩa và chuỗi đối chiếu phù hợp); thiếu thì trả unavailable/null với reason code (đề xuất `RISK_FREE_SERIES_UNAVAILABLE`), không mặc định 0. Các metric không phụ thuộc risk-free vẫn có thể chạy khi inputs khác đã đủ chuẩn.

## Ma trận first-wave

| Dataset | Nguồn sơ cấp/ứng viên | Quan sát về coverage | Quyền dùng | M0 gate |
| --- | --- | --- | --- | --- |
| Fund NAV | Dragon Capital: DCDS, E1VFVN30, FUEVFVND; VinaCapital VEOF; các ứng viên chưa kiểm trong lượt này: MBVF, VCBF-BCF, VESAF, SSISCA, BVFED, FUEVN100, FUESSVFL | History/biểu đồ công khai nhưng chưa đếm 37 tháng cho mỗi 3 quỹ; chưa có CSV sample được phép | Chưa xác minh | Chưa đạt |
| CPI | NSO niên giám (MoM 2020–24); PX-Web metadata riêng | Niên giám bảng tháng 2020–24; PX-Web selections không chứng minh giá trị ô/cửa sổ; chưa căn cửa sổ NAV | Chưa xác minh reuse; metadata PX-Web “Bản quyền: Không” | Chưa đạt |
| Benchmark | HOSE VNAllshareTRI, VN30TRI; HNX bond yield/index là candidate | Factsheet/chart và sản phẩm data-feed; chưa có monthly series đếm được trên cửa sổ NAV | HOSE nêu yêu cầu chấp thuận cho dùng chỉ số; quyền project chưa xác minh. HNX quyền chưa xác minh | Chưa đạt |
| Risk-free (optional) | NHNN rate publications; HNX Yield Curve | Một NHNN PDF đã rà là dải rate theo kỳ hạn; chưa xác minh chuỗi tháng/khớp kỳ. HNX là candidate | Chưa xác minh | Không chặn M0; các metric cần chuỗi bị BLOCKED |

## Provenance và kiểm soát chất lượng

Mọi series cần lưu URL canonical, tổ chức phát hành, tên/mã dataset, mã instrument, ngày tham chiếu, publication timestamp nếu nguồn xác nhận, thời điểm lấy UTC, unit/currency/frequency/basis, revision/checksum nếu được phép, phương thức lấy dữ liệu được chủ nguồn chấp thuận, điều khoản/attribution và quy tắc chuẩn hóa. Giá trị sửa đổi phải tạo revision; không ghi đè lịch sử. Ngày định giá NAV theo Asia/Ho_Chi_Minh, publication/ingestion theo UTC. Không nội suy, không lấp số 0 và không coi missing là valid zero return.

Chưa có endpoint/docs/hợp đồng tương ứng được cấp cho dự án về API, quota, auth, điều khoản machine access hay lịch sửa số liệu. HOSE có công bố Webservice/API và Index Feed; điều này không chứng minh dự án đã có feed/credential/license. Không dùng endpoint ẩn hay vượt cơ chế truy cập. Mẫu thử chỉ thu sau khi chủ nguồn cho phép và theo phương thức chính thức.

## Quyết định và hành động để mở lại gate

**NO-GO để chuyển M1:** chưa được triển khai adapter ingest hoặc tuyên bố so sánh quỹ hợp lệ. Đã xác minh các đầu mối công bố: Dragon Capital có lịch sử NAV theo ngày và ba ứng viên phù hợp để tiếp tục thẩm tra; VinaCapital công bố Daily NAV; NSO có bảng CPI MoM; HOSE có quy tắc/factsheet index và công bố dịch vụ data feed/API; NHNN có bản tin lãi suất. Chưa xác minh điều kiện cốt lõi về coverage 37 tháng thực sự truy xuất được và quyền sử dụng. CPI/benchmark cũng chưa có coverage và rights được chứng minh trên cửa sổ NAV chung.

Mở lại gate M0/M1 khi: (1) có terms/license hiện có hoặc xác nhận quyền ingest/lưu/dẫn xuất/reuse cho NAV, CPI và benchmark, kèm attribution; (2) có dữ liệu mẫu CSV/export được phép; (3) đếm tối thiểu 37 mốc tháng liên tiếp cho ít nhất 3 quỹ, CPI và một benchmark chung có basis tương thích; (4) ghi rõ ngày định giá/tham chiếu, đơn vị, currency, return basis và provenance. Không yêu cầu M0 phải có API/quota/correction docs; cần tài liệu adapter/API tương ứng khi chọn triển khai adapter ở M2. Benchmark assignment riêng từng quỹ được kiểm ở M2/M3; M0 kiểm ít nhất một benchmark chung phù hợp §11.1. Risk-free là optional, nhưng metric cần risk-free phải BLOCKED cho tới khi có chuỗi được phép.

## Căn cứ trong repo

Theo [Finance Worker handoff](finance-worker-investment-handoff.md), không tự suy ra upstream API, license, coverage hay dữ liệu thật; ghi rõ thiếu hụt và nguồn. [ADR-0003](../adr/0003-investment-database.md) yêu cầu provenance/revision và tách dữ liệu đầu tư. Quy tắc handoff về tính toán cần 37 mức tháng cho 36 lợi nhuận tháng, dùng cùng khoảng và basis, không nội suy; CPI phải dùng mức cùng base hoặc nối MoM; metric cần risk-free phải unavailable khi chuỗi đó thiếu.
