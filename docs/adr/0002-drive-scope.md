# ADR-0002: Cấu hình phạm vi OAuth của Google Drive

## Trạng thái

accepted

## Bối cảnh

[ADR-0001](0001-document-worker.md) thiết lập `drive.file` làm quyền mặc định.
Một quản trị viên có thể cần cấu hình nhiều thư mục đã có bằng ID và cấp quyền
một lần cho tài khoản dùng để chạy Worker.

## Phương án

- Giữ `drive.file` và cấp quyền theo thư mục qua Picker.
- Cho phép quản trị viên chọn `drive` trong cấu hình và thực hiện cấp quyền mới.
  Google áp dụng yêu cầu dành cho scope hạn chế với lựa chọn này.

## Quyết định ngày 2026-12-18

Giữ `drive.file` mặc định. Chấp nhận `drive` khi quản trị viên chọn rõ trong
cấu hình và tài khoản cấp đúng phạm vi. Giữ danh sách thư mục đích và quyền của
client MCP theo ADR-0001.

- [Phạm vi Google Drive API](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)
