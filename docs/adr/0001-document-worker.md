# ADR-0001: Kiến trúc Document Worker

## Trạng thái

accepted

## Bối cảnh

Worker nhận lệnh nhập tài liệu từ trợ lý qua HTTPS. Handoff yêu cầu Python
3.12+ cho dịch vụ triển khai trên Ubuntu 24.04, trong khi cấu hình Ruff của
repo hiện kiểm tra cú pháp Python 3.11.

## Phương án

- Tích hợp nhà cung cấp OAuth ngoài và dùng MCP SDK quản lý discovery, xác
  thực và giao thức Streamable HTTP.
- Tự cấp token trong Worker sẽ buộc dịch vụ xử lý vòng đời tài khoản, đăng ký
  OAuth client và thu hồi quyền.
- Dùng ID Drive sinh trước, lưu trước khi gửi dữ liệu. Dùng app properties để
  đối chiếu danh tính nội dung khi khôi phục.

## Quyết định ngày 2026-12-18

- Chạy dịch vụ bằng Python 3.12, giữ cấu hình Ruff hiện có.
- Dùng MCP SDK v1 với OAuth resource server. Nhà cung cấp OAuth cần trả về
  audience trùng URL MCP, thời hạn, scope, client ID và chủ thể trong kết quả
  introspection. Triển khai đăng ký client bằng cơ chế nhà cung cấp hỗ trợ.
- Dùng quyền Google Drive `drive.file`. Cấp quyền cho ứng dụng vào từng thư
  mục hiện có qua Google Picker hoặc dùng thư mục do cùng ứng dụng tạo.
- Xác minh kết nối ChatGPT trên HTTPS và nghiệm thu ghi vào thư mục Drive thử
  nghiệm sau khi có môi trường và thông tin truy cập. Dùng MCP SDK và Drive
  giả lập để kiểm tra các luồng tại máy phát triển.

## Tham chiếu

- [Xác thực OAuth cho MCP của OpenAI](https://developers.openai.com/plugins/build/auth)
- [Xác thực trong MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/run/authorization.md)
- [Tải tệp lên Google Drive](https://developers.google.com/workspace/drive/api/guides/manage-uploads)
- [Phạm vi Google Drive API](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)
