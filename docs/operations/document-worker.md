# Hướng dẫn quản trị Document Worker

## 1. Trạng thái triển khai

Dùng môi trường thử nghiệm để xác minh client thực qua HTTPS và quy trình nhập
vào thư mục Google Drive thử nghiệm trước khi mở dịch vụ. Nghiệm thu trên thư
mục chuyên dụng và PDF thử nghiệm.

Quyết định về OAuth, quyền Drive và xác minh client được ghi trong
[ADR-0001](../adr/0001-document-worker.md). Handoff kỹ thuật ở
[kế hoạch Document Worker](../plans/document-worker-handoff.md).

## 2. Điều kiện tiên quyết

- Ubuntu Server 24.04, Docker Engine và Docker Compose plugin.
- DNS công khai trỏ tới máy chủ; firewall chỉ mở HTTPS công khai.
- Nhà cung cấp OAuth bên ngoài hỗ trợ OAuth 2.0, PKCE `S256`, introspection
  HTTPS và đăng ký/cấu hình client theo chính sách của tổ chức.
- Tài khoản Google có thể cấp quyền `drive.file` cho ứng dụng.
- Tạo một thư mục Drive riêng để thử nghiệm và một thư mục riêng cho mỗi alias.

Các file triển khai ở root là `compose.yaml`, `Dockerfile`,
`.env.example`; mẫu ứng dụng ở `deploys/worker.example.yaml`, cấu hình proxy ở
`deploys/nginx.conf.template` và quy tắc egress ở `deploys/worker-egress.sh`.
Kiểm tra các file này và giá trị môi trường trước khi chạy hướng dẫn.

## 3. Chuẩn bị Google Drive

Worker mặc định dùng OAuth scope `drive.file`. Scope này
chỉ cho phép ứng dụng làm việc với file/thư mục được tạo bởi ứng dụng hoặc được
người dùng chọn/cấp quyền cho ứng dụng.

Để dùng thư mục hiện có, quản trị viên cần cấp quyền cho ứng dụng qua Google
Picker hoặc luồng chọn thư mục tương đương. Một lựa chọn khác là để ứng dụng tạo
thư mục đích. Không giả định rằng chỉ có folder ID là đủ để truy cập thư mục.
Kiểm tra từng thư mục bằng tài khoản OAuth trước khi đưa alias vào cấu hình.

### 3.1 Ghi nhận refresh token

Tạo OAuth Desktop client trong Google Cloud Console, tải cấu hình xuống máy quản
trị an toàn và đặt tên `desktop-config.json`. Không commit file này. Tạo thư mục
bí mật chỉ quản trị viên truy cập được, ví dụ `/secure/dir`, rồi chạy:

```sh
uv run --python 3.12 --locked --group enrollment python scripts/enroll_drive.py desktop-config.json /secure/dir/google_token
```

Đăng nhập trong trình duyệt để cấp quyền ngoại tuyến. Với thư mục có sẵn, bật
Google Picker API trong cùng Google Cloud project rồi thêm
`--folder-id GOOGLE_DRIVE_FOLDER_ID` vào lệnh enrollment. Chọn thư mục và xác
nhận trong Picker bằng tài khoản có quyền ghi. Script yêu cầu một đường dẫn
đầu ra mới nếu file token cũ còn tồn tại và ghi token mới với quyền `0600`. Đưa
`google_token` vào `WORKER_CREDENTIALS_DIR` khi triển khai; không chép token vào
YAML, image Docker, log hay Git. Thu hồi và tạo lại token nếu bị lộ.

### 3.2 Cấp quyền Drive toàn bộ

[ADR-0002](../adr/0002-drive-scope.md) mô tả quyền mở rộng theo cấu hình.

Để quản trị viên chọn quyền Drive toàn bộ, thêm
`https://www.googleapis.com/auth/drive` trong phần **Data Access** của Google Auth
Platform. Chạy enrollment bằng cùng OAuth Desktop client và thêm `--scope drive`.
Dùng đường dẫn đầu ra mới và chấp thuận lại trong trình duyệt để nhận refresh token
có scope mới. Đồng bộ `drive_scope: drive` trong YAML với token đó rồi khởi động
lại Worker. Google xếp scope này vào nhóm hạn chế. Các alias trong `destinations`
và quyền trong `clients` vẫn áp dụng cho thao tác qua MCP.

- [Phạm vi Google Drive API](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

## 4. OAuth client và chính sách truy cập

Worker không phát hành access token cho client. Cấu hình một OAuth resource server
ở IdP bên ngoài và thiết lập client MCP theo hướng dẫn của IdP/client. Bắt buộc
HTTPS, Authorization Code với PKCE `S256`; không bật implicit flow hoặc password
grant.

Resource/audience phải khớp chính xác URL MCP công khai, gồm scheme, host, port
nếu khác mặc định và path, ví dụ `https://worker.example.com/mcp`. IdP introspection
phải trả token đang hoạt động cùng `aud`, `exp`, `client_id`, `sub` và scope được
cấu hình (`worker` mặc định). Worker từ chối token hết hạn, sai audience, thiếu
client/subject hoặc thiếu scope.

Trong `clients`, khai báo ánh xạ client ID tới tập alias mà client được phép dùng.
Không cấp quyền rộng hơn mức cần thiết. Ví dụ cấu trúc YAML:

```yaml
resource_url: https://worker.example.com/mcp
issuer: https://id.example.com/
introspection_url: https://id.example.com/oauth/introspect
required_scope: worker
clients:
  client-id-do-idp-cap: [vnd_annual_reports]
allowed_origins:
  - https://chatgpt.com
destinations:
  vnd_annual_reports: DRIVE_FOLDER_ID
  vnd_research: ANOTHER_DRIVE_FOLDER_ID
downloader:
  allowed_hosts: [www.vndirect.com.vn, vndirect.com.vn]
  max_file_size_mb: 100
  connect_timeout_seconds: 10
  read_timeout_seconds: 60
  total_timeout_seconds: 120
  max_redirects: 3
```

Mỗi alias phải có folder ID khác nhau. `clients` chỉ được nhắc tới alias đã có
trong `destinations`. Thêm nguồn tải mới chỉ sau khi quản trị viên xác minh host.
Các URL trong `resource_url`, `issuer`, `introspection_url` phải là HTTPS, không
chứa query, fragment hay thông tin đăng nhập. `resource_url` phải có path MCP cụ
thể và không kết thúc bằng dấu `/`.

## 5. Bí mật và biến môi trường

Tạo `.env` từ `.env.example` với quyền hạn chế, rồi điền các giá trị đúng môi
trường. Lưu `.env` ở ngoài lịch sử Git. Compose đọc các biến sau.

- `WORKER_MCP_HOST`: hostname công khai của Worker.
- `WORKER_CONFIG_FILE`: đường dẫn file YAML trên host.
- `WORKER_CREDENTIALS_DIR`: thư mục chứa `google_token` và
  `introspection_secret`.
- `WORKER_INTROSPECTION_CLIENT_ID`: client ID dùng để gọi introspection.
- `WORKER_TLS_DIR`: thư mục chứa `fullchain.pem` và `privkey.pem`.
- `WORKER_HTTPS_PORT`: cổng HTTPS trên host, mặc định `443`.
- `WORKER_CPUS`: giới hạn CPU của Worker, mặc định `3.0` trên máy 4 vCPU.

Giữ `google_token`, `introspection_secret` và private key ngoài image và ngoài
repository. Cấp quyền đọc tối thiểu cho UID dịch vụ Worker `10001` với token, và
UID Nginx `101` với chứng thư TLS. Không in biến môi trường hoặc header xác thực
vào log. Luân chuyển token/secret theo chính sách tổ chức.

## 6. Cài đặt và khởi chạy

Từ root checkout đã được rà soát, kiểm tra cấu hình YAML, file TLS, token và quyền
file. Trên host Docker dùng backend iptables, chạy script egress trước khi khởi
động ứng dụng. Áp dụng lại rule sau khi host khởi động hoặc khi firewall được
nạp lại. Docker cần Compose hỗ trợ `gw_priority` (2.33.1 trở lên).

```sh
sudo ./deploys/worker-egress.sh
docker compose config --quiet
docker compose up --build -d --wait
```

Nginx publish HTTPS. Worker lắng nghe cổng nội bộ `8000` và dùng DNS tích hợp
của Docker. Script cho phép DNS TCP và UDP cổng `53` tới đúng địa chỉ IPv4
resolver của host. Script đọc `/etc/resolv.conf` và dùng cấu hình upstream
của systemd-resolved nếu host dùng stub. Khi Docker dùng resolver riêng, truyền
các địa chỉ IPv4 tương ứng sau tên script, ví dụ
`sudo ./deploys/worker-egress.sh 192.168.1.53`.
Firewall giới hạn các kết nối mới còn lại của mạng egress ở IPv4 công khai qua
TCP `443`. Allowlist trong Worker giới hạn nguồn PDF và đích chuyển hướng.
IdP, Drive và nguồn tài liệu cần có bản ghi IPv4 công khai.
Nếu triển khai trên host có tài nguyên nội bộ dùng dải IP công khai, thêm các
dải đó vào chính sách chặn egress của host trước khi chạy Worker.

Xem log không chứa token:

```sh
docker compose logs --tail=100 nginx document-worker
```

`GET /healthz` và `GET /readyz` là endpoint nội bộ cho health check. Không công bố
chúng ra Internet. Readiness yêu cầu kiểm tra được các thư mục Drive đã cấu hình.
Kiểm tra readiness từ container và gọi `worker_health` qua MCP client đã xác thực.

```sh
docker compose exec -T document-worker python -c 'from urllib.request import urlopen; print(urlopen("http://127.0.0.1:8000/readyz").status)'
```

## 7. Cập nhật và dừng dịch vụ

Lưu bản sao cấu hình hiện hành trước khi cập nhật. Lấy phiên bản đã rà soát, kiểm
tra thay đổi, sau đó chạy:

```sh
docker compose up --build -d
```

Theo dõi trạng thái và log; xác nhận `ready` và gọi `worker_health` bằng client
dự kiến. Khi dừng có kế hoạch:

```sh
docker compose stop document-worker
```

Worker cố gắng hoàn tất công việc trong thời hạn shutdown cấu hình; các claim còn
dở được phục hồi khi khởi động lại. Không xoá volume `worker-data` khi dừng hoặc
nâng cấp.

## 8. Sao lưu và khôi phục SQLite

Cơ sở dữ liệu nằm trong volume `worker-data` tại `/data/worker.db`. Dùng SQLite
online backup API để tạo bản sao nhất quán khi dịch vụ đang chạy. Lệnh dưới đây
chạy trong container, không ghi đè file đang mở:

```sh
docker compose exec -T document-worker python -c 'import sqlite3; src=sqlite3.connect("/data/worker.db"); dst=sqlite3.connect("/data/worker.db.backup"); src.backup(dst); dst.close(); src.close()'
```

Sao chép file backup ra kho lưu trữ được bảo vệ theo quy trình của tổ chức. Kiểm
tra bản backup bằng `PRAGMA integrity_check` trên bản sao. Bản sao chứa metadata
và lịch sử tác vụ; bảo vệ nó như dữ liệu nội bộ.

Để khôi phục, dừng Worker trước, sao chép backup đã xác minh về
`/data/worker.db` trong volume đúng quyền sở hữu, rồi khởi động lại. Không khôi
phục bằng cách ghi đè database đang được Worker mở. Ví dụ nếu file backup đã được
đặt an toàn tại `/data/worker.db.restore`:

```sh
docker compose stop document-worker
docker compose run --rm --no-deps --entrypoint python document-worker -c 'from pathlib import Path; db=Path("/data/worker.db"); backup=db.with_suffix(".db.restore"); backup.chmod(0o600); db.with_suffix(".db-wal").unlink(missing_ok=True); db.with_suffix(".db-shm").unlink(missing_ok=True); backup.replace(db)'
docker compose up -d document-worker
```

Sau khôi phục, kiểm tra log, readiness, số task và tài liệu qua MCP với client
được cấp quyền. Giữ bản backup gốc cho đến khi xác nhận khôi phục thành công.

## 9. Xử lý sự cố

- **MCP trả 401/403:** kiểm tra audience, thời hạn token, scope, `client_id`
  và `sub`. Lỗi khi gọi IdP hoặc xác thực introspection trả HTTP 503 với
  `Retry-After: 5`. Log chỉ ghi trạng thái hoặc loại lỗi đã lọc.
- **Readiness không đạt:** kiểm tra kết nối HTTPS tới IdP/Drive, quyền token tới
  từng folder, alias và folder ID. Chỉ kiểm tra từ máy quản trị được phép.
- **Nguồn bị từ chối:** xác nhận host nằm trong allowlist và chỉ thêm sau khi
  xác minh. Không nới DNS/egress thành mạng riêng hoặc tùy ý.
- **Drive từ chối folder:** cấp quyền ứng dụng qua Picker hoặc dùng folder do
  ứng dụng tạo; scope `drive.file` không tự cấp quyền cho mọi folder.
- **Khôi phục tác vụ:** theo dõi task status qua MCP; retry chỉ tác vụ có item lỗi
  đủ điều kiện. Nếu phiên upload còn hạn, Worker hỏi Drive đã nhận tới byte nào
  rồi gửi tiếp. File PDF đã kiểm tra được giữ trong thư mục tạm giữa các lượt
  retry tự động. Khi phiên trả 404 hoặc 410, Worker mở phiên mới với ID Drive đã
  dự trữ. Khi SQLite còn tham chiếu tới file đã bị xóa, đưa vào thùng rác hoặc
  chuyển đi, lần nhập lại kiểm tra quyền ghi thư mục trước khi tạo bản mới.

## 10. Nghiệm thu sau triển khai

Các bài kiểm tra từ môi trường triển khai còn chờ. Trước khi đưa vào sử dụng, cần
xác minh client MCP dự kiến có thể kết nối HTTPS, hoàn tất OAuth, khám phá tool và
gọi `worker_health`. Sau đó dùng tài liệu PDF thử nghiệm và Drive folder thử
nghiệm để kiểm tra import, kết quả, duplicate, quyền truy cập và khôi phục. Ghi lại
kết quả cùng môi trường đã thử trong biên bản triển khai.
