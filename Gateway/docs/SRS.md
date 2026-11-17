# SRS — IoT Gateway Processing Testbed

> Milestone 04.2 extends the historical field/profile rules below with the
> approved [M04 contract](../../docs/contracts/m04/README.md). node_01 supports
> all 30 registered fields; node_02 retains its three gas fields. Strict UTF-8
> and diagnostic consistency checks now apply. AT11 uses node_02 temperature
> as the unauthorized pair. Rate, replay, durable acceptance and delivery
> boundaries remain unchanged; see the [implementation report](../../docs/contracts/m04/implementation-report.md).

> Structural refactor: paths have been relocated without changing requirements.
> The original CODEX_TASK and package README are preserved as annexes below.
> Canonical schema: `config/node_data.schema.json`; defaults: `config/common.toml`.
> Authored reports are in `docs/`; generated evidence is in `.local/reports/`.

**Mã tài liệu:** SRS-GW-001  
**Phiên bản:** 1.0  
**Ngày:** 2026-11-09  
**Trạng thái:** Đặc tả đầu vào để Codex triển khai, chưa phải kết quả kiểm thử  
**Ngôn ngữ triển khai:** Python 3.13 (mục tiêu tương thích)

## 1. Mục tiêu và bối cảnh

Phát triển và kiểm thử **phần mềm xử lý dữ liệu tại IoT Gateway** trên Ubuntu 26.04.1 LTS chạy trong VMware. Kết quả phải có thể triển khai trên **Raspberry Pi Zero 2W chạy Debian 13 / Python 3.13.5** với cùng mã nguồn xử lý; các khác biệt được tách vào cấu hình triển khai.

Gateway thật là thành phần trung gian trong mô hình IoT Node → Gateway → Server. Môi trường thử nghiệm này chỉ kiểm chứng **data plane và chính sách bảo mật ở lớp ứng dụng**, không mô phỏng phần cứng hay chức năng vô tuyến.

**Ngoài phạm vi:** cấu hình Wi-Fi AP+STA, `hostapd`, `dnsmasq`, NAT, DHCP, driver Wi-Fi Raspberry Pi, ESP32 firmware, backend thực, InfluxDB, Grafana, giao diện web và hệ thống IDS.

## 2. Môi trường và bộ công nghệ

| Hạng mục | Môi trường phát triển | Môi trường triển khai thật |
|---|---|---|
| OS | Ubuntu 26.04.1 LTS, VMware | Debian 13, Raspberry Pi Zero 2W |
| Python hệ thống | 3.14.4 | 3.13.5 |
| Python ứng dụng | **3.13 trong `venv` riêng** | **3.13 trong `venv` riêng** |
| Local broker | Eclipse Mosquitto | Eclipse Mosquitto |
| Xử lý & mock clients | Python + Paho MQTT 2.x | Python + Paho MQTT 2.x (xử lý) |
| Schema | `jsonschema` | `jsonschema` |
| Rate limit / replay / log / trạng thái | `time`, `datetime`, `sqlite3`, `logging` chuẩn | Như VM |
| Cấu hình không bí mật | TOML (`tomllib` chuẩn Python) | Như VM |
| Tests | `pytest` | Có thể chạy smoke/integration tests thích hợp |
| Quản lý daemon | `systemd` | `systemd` |

- **Không dùng Docker** trong bản triển khai chuẩn.
- **Không thay `/usr/bin/python3` hoặc Python hệ thống Ubuntu.** Nếu chưa có Python 3.13, Codex chọn cách cài song song có thể kiểm chứng (ví dụ `pyenv`) sau khi khảo sát VM.
- Pin phiên bản dependency và ghi lock/constraints sau khi cài và chạy tests thành công trên Python 3.13. Không khóa tùy tiện khi chưa kiểm tra.
- MQTT sử dụng **3.1.1** và **QoS 1** cho telemetry để thuận tiện tương thích với ESP32. Không dùng retain đối với telemetry.

## 3. Kiến trúc thử nghiệm

```text
  Mock Node 01 (Python) ─┐
                        ├─ MQTT → [Local Mosquitto:127.0.0.1:1883]
  Mock Node 02 (Python) ─┘                │ subscribe node/+/data
                                         ▼
                             [Python Gateway Processing]
                              ├─ Identity / topic consistency
                              ├─ JSON/schema/range validation
                              ├─ Rate limiting
                              ├─ Timestamp freshness + replay
                              ├─ Logging + counters
                              └─ Forward valid data only
                                         │ MQTT over TLS / QoS 1
                                         ▼
                        [Mock Server Mosquitto:127.0.0.1:8883]
                                         │ subscribe gateway/forward
                                         ▼
                               [Python Mock Receiver]
```

**Hai Mosquitto instance thực**, cấu hình và dữ liệu riêng, chạy trong cùng VM. Mock Server chỉ nhận/đối chiếu dữ liệu, **không xây server/backend/database**. Sử dụng CA/certificate thử nghiệm có hostname/SAN phù hợp cho cổng TLS 8883; **không vô hiệu hóa xác minh chứng chỉ**.

**Khi chuyển sang Pi:** Local Broker chạy trên Pi; Python Processing chạy cùng máy; `server.host` đổi từ loopback sang địa chỉ DNS/IP server thật; mock node được thay bởi ESP32 dùng cùng topic và payload contract. Cổng listener/node network binding là cấu hình môi trường, không được hardcode trong Python.

## 4. Quy ước MQTT và danh tính

### 4.1. Topics

| Mục đích | Topic | Publisher → Subscriber |
|---|---|---|
| Node uplink | `node/<device_id>/data` | Node → Gateway Processing |
| Gateway uplink | `gateway/forward` | Gateway Processing → Mock Receiver |

- Danh sách thiết bị ban đầu: `node_01`, `node_02`; đọc từ cấu hình whitelist.
- Mỗi Node đăng nhập local Mosquitto bằng **username trùng `device_id`**, mật khẩu riêng.
- Local ACL chỉ cho `node_01` publish `node/node_01/data`, `node_02` publish `node/node_02/data`; chỉ tài khoản `gateway_local` được subscribe `node/+/data`.
- Cấm anonymous login. Các tài khoản không được cấp quyền không thể subscribe hoặc publish ngoài ACL.
- Gateway Processing kiểm tra **`device_id` trong JSON phải khớp `device_id` trong topic** và nằm trong whitelist. Kiểm tra này **không thay thế** xác thực MQTT tại Broker.
- Phần mềm subscriber không được giả định có thể đọc username thực của publisher từ thông điệp MQTT; danh tính được ràng buộc tại Broker thông qua credentials + ACL.
- Mock Server có tài khoản gateway được cấp **publish-only** `gateway/forward`, receiver được cấp **read-only** topic đó; cấm anonymous login.
- Với MQTT 3.1.1, việc publish vào topic trái phép có thể bị broker âm thầm bỏ qua. Kiểm thử ACL phải đối chiếu **không có thông điệp trái phép đến subscriber** và logs broker; không chỉ dựa vào giá trị trả về của publish.

### 4.2. Quy định gửi nhận

- MQTT v3.1.1; telemetry QoS 1; `retain=false`.
- Publisher/sender dùng `client_id` duy nhất, hạn chế trùng để không đá phiên nhau.
- Receiver phân biệt payload hợp lệ, rejected, trạng thái forwarding; không đánh đồng việc tiếp nhận từ Local Broker với việc Server Broker đã xác nhận.
- Kết nối tự thử lại với backoff hữu hạn, logging hợp lý (không spam log).

## 5. Hợp đồng dữ liệu Node (v1)

Ví dụ **Node 01** (BME280):

```json
{
  "device_id": "node_01",
  "message_id": "e9b219d5-b112-49ed-bb52-98230581b76b",
  "timestamp": "2026-11-09T16:00:00Z",
  "measurements": {
    "temperature_c": 26.4,
    "humidity_pct": 61.5,
    "pressure_hpa": 1008.2
  }
}
```

Ví dụ **Node 02** (ENS160):

```json
{
  "device_id": "node_02",
  "message_id": "f7041e1a-d083-4e89-b816-e0ad6b495e58",
  "timestamp": "2026-11-09T16:00:01Z",
  "measurements": {
    "aqi": 2,
    "tvoc_ppb": 140,
    "eco2_ppm": 710
  }
}
```

Đây là **ví dụ cấu trúc**, timestamp phải được tạo bằng thời gian UTC hiện tại khi chạy integration tests.

### 5.1. Quy tắc schema

- Top-level bắt buộc: `device_id` (string), `message_id` (UUIDv4 string), `timestamp` (RFC 3339 / ISO 8601 UTC với hậu tố `Z`), `measurements` (object không rỗng).
- Thiết bị chỉ được dùng các `device_id` đã đăng ký. Cấu hình gán trường đo hợp lệ cho từng Node.
- Không chấp nhận trường top-level hoặc measurement field không được khai báo; không chấp nhận `NaN`, `Infinity`, số biểu diễn dưới dạng string, boolean thay cho số, `null`, payload JSON lớn hơn **2048 bytes**.
- Cho phép mỗi Node gửi **một phần** measurement của sensor được gán, miễn có ít nhất một trường hợp lệ.
- Ngưỡng xác minh dữ liệu mặc định (có thể chỉnh qua schema/config, dùng cho kiểm thử, **không phải tuyên bố giới hạn chính xác của cảm biến thực**):

| Trường | Kiểu | Miền chấp nhận |
|---|---|---|
| `temperature_c` | number | -40 đến 85 |
| `humidity_pct` | number | 0 đến 100 |
| `pressure_hpa` | number | 300 đến 1100 |
| `aqi` | integer | 1 đến 5 |
| `tvoc_ppb` | integer | 0 đến 65000 |
| `eco2_ppm` | integer | 400 đến 65000 |

Schema JSON Draft 2020-12 kèm theo ở `config/node_data.schema.json`. Sử dụng `FormatChecker` và kiểm tra bổ sung cho UUIDv4, UTC `Z` để đảm bảo hành vi nhất quán.

### 5.2. Dữ liệu chuyển tiếp

Gateway publish vào `gateway/forward` **chỉ sau khi qua các bước kiểm tra**. Payload đầu ra giữ đủ các trường nguồn và thêm metadata Gateway:

```json
{
  "gateway_id": "gw_01",
  "device_id": "node_01",
  "message_id": "e9b219d5-b112-49ed-bb52-98230581b76b",
  "timestamp": "2026-11-09T16:00:00Z",
  "processed_at": "2026-11-09T16:00:00.150Z",
  "measurements": {
    "temperature_c": 26.4,
    "humidity_pct": 61.5,
    "pressure_hpa": 1008.2
  }
}
```

Mock Receiver dùng `(device_id, message_id)` để xác nhận tính tương ứng; không tự sửa số đo hoặc đơn vị. `processed_at` là thời gian UTC tại Gateway, không dùng thay timestamp nguồn.

## 6. Yêu cầu chức năng (Functional Requirements)

| ID | Yêu cầu | Hành vi có thể kiểm chứng |
|---|---|---|
| FR-01 | MQTT Local Broker | Không anonymous; auth + ACL theo user/topic; nhận được publish hợp lệ. |
| FR-02 | Node mock | Tạo JSON hợp lệ/có lỗi có chủ đích; có chế độ số lượng, tần suất, seed tái lập. |
| FR-03 | Topic & device binding | Chỉ chấp nhận Node nằm whitelist và `device_id` payload khớp topic. |
| FR-04 | Data Validation | Reject JSON malformed, schema/type/range/field sai, message >2048 bytes. |
| FR-05 | Rate Limiting | Token bucket riêng theo `device_id`; mặc định **5 msg/s**, burst tối đa **10**, cấu hình được. |
| FR-06 | Timestamp freshness | Reject timestamp cũ hơn **120 s** hoặc vượt hiện tại quá **30 s**. So theo UTC, yêu cầu clock đồng bộ trên thiết bị thật. |
| FR-07 | Anti-Replay | Reject `(device_id, message_id)` đã được chấp nhận trong cửa sổ. Lưu cache bằng `sqlite3` để không mất sau restart của process; giữ ít nhất **10 phút**. |
| FR-08 | Forwarding | Chỉ forward valid accepted messages qua MQTT over TLS đến Mock Server Broker, QoS 1, retain=false. |
| FR-09 | Logging | Structured JSONL hoặc JSON journald; có timestamp UTC, device_id (nếu xác định được), message_id (nếu hợp lệ), outcome, reason_code, latency; không ghi passwords/secrets. |
| FR-10 | Counters / summary | Đếm `received`, `accepted`, `rejected_by_reason`, `forwarded_confirmed`, `forward_failed`, tính reject/forward ratio; xuất được báo cáo máy đọc. |
| FR-11 | systemd | Gateway Processing chạy dưới user quyền tối thiểu, có thể start/stop/restart; cấu hình được autostart và log. |
| FR-12 | Config & portability | Cùng source code, `vm.toml` và `pi.toml` khác nhau ở endpoint/paths/runtime; secrets qua env/file không commit. |
| FR-13 | Automated testing | Unit tests, integration tests với broker thật, TLS + ACL tests, stress test có báo cáo. |

### 6.1. Trình tự xử lý một bản tin

1. Nhận topic + bytes từ Local Broker; tăng `received`.
2. Kiểm tra topic chuẩn và Node nằm whitelist; áp dụng token bucket cho Node định danh qua topic để bao gồm cả payload hỏng trong quota.
3. Kiểm tra kích thước, parse JSON, schema, các trường đo đúng loại sensor đã cấu hình; xác nhận `device_id` JSON khớp topic.
4. Kiểm tra timestamp có UTC và còn trong cửa sổ cho phép.
5. Tra cache SQLite của `(device_id, message_id)` để chống replay.
6. Forward qua TLS đến Server broker; chờ xác nhận publish QoS 1, có timeout được cấu hình.
7. Ghi trạng thái gửi và cập nhật replay cache/counters/log. **Chỉ tăng `forwarded_confirmed` khi có xác nhận từ MQTT client**; không đồng nghĩa backend đã lưu DB.

**Ưu tiên reason code:** bước nào từ chối đầu tiên thì ghi reason code của bước đó. Các test phải cô lập nguyên nhân khi kỳ vọng một reason code cụ thể.

### 6.2. Reason codes yêu cầu

- `UNKNOWN_DEVICE`, `INVALID_TOPIC`, `RATE_LIMIT_EXCEEDED`
- `PAYLOAD_TOO_LARGE`, `INVALID_JSON`, `SCHEMA_INVALID`, `DEVICE_ID_MISMATCH`, `SENSOR_FIELDS_NOT_ALLOWED`
- `TIMESTAMP_OUT_OF_WINDOW`, `REPLAY_DETECTED`
- `FORWARD_TIMEOUT`, `FORWARD_FAILED` (lỗi giao nhận, **không phải dữ liệu độc hại**)
- `ACCEPTED`, `FORWARDED_CONFIRMED` (trạng thái thành công)

**AUTH_FAILED và ACL_DENIED thuộc broker**, phải đối chiếu ở broker logs / kết quả end-to-end; Python Gateway không được nhận các payload đã bị broker chặn.

### 6.3. Semantics khi mất kết nối Server

- **MVP:** Reconnect/backoff, log và đếm lỗi forward; không được báo forward thành công khi chưa có PUBACK/xác nhận tương đương từ client.
- Không tuyên bố bảo đảm **exactly-once** hay bảo đảm không mất dữ liệu khi VM tắt đột ngột. MQTT QoS 1 có thể tạo trùng lặp sau recovery; receiver/server thực cần xử lý idempotent theo `(device_id, message_id)`.
- Store-and-forward bền vững (SQLite outbox), MQTT offline persistence nâng cao được xếp **Phase 2**, chỉ thực hiện sau khi MVP hoàn tất và có kiểm thử riêng.

## 7. Cấu hình mặc định và tách môi trường

Tham chiếu `config/common.toml`. Có ba lớp: **common config → environment config → secrets qua environment variables**.

| Tham số | Mặc định VM | Dự kiến Pi |
|---|---|---|
| Local MQTT host | `127.0.0.1` | `127.0.0.1` (processing) |
| Local MQTT port | `1883` | `1883` |
| Server MQTT host | `127.0.0.1` | DNS/IP Server thật |
| Server MQTT port | `8883` | `8883` (TLS) |
| Server TLS | bắt buộc | bắt buộc |
| Topic uplink | `node/+/data` | không đổi |
| Topic forwarded | `gateway/forward` | không đổi |
| Gateway ID | `gw_01` | được cấu hình |
| Rate | `5 msg/s/device`, burst `10` | không đổi mặc định |
| Timestamp | past=120s, future=30s | không đổi mặc định |
| Replay cache | SQLite, TTL=600s | không đổi |

**Không commit:** mật khẩu MQTT, private keys, file `*.env` chứa secrets, state DB, logs, certificates có private key. Có thể commit **test CA public certificate** và file `.example`, không commit CA private key.

## 8. Yêu cầu phi chức năng

- **NFR-01 Reproducible:** có `scripts/bootstrap.sh`, `scripts/test.sh`, `scripts/report.py` hoặc lệnh tương đương; đầu ra và trạng thái test phải tái lập với mock data theo seed.
- **NFR-02 Portable:** không phụ thuộc `x86_64`, API riêng Ubuntu, đường dẫn cố định VM; hỗ trợ Debian 13 ARM64 với Python 3.13.
- **NFR-03 Simple:** tối thiểu dependencies; không Docker, Redis, web frontend, Node-RED, database nặng.
- **NFR-04 Least privilege:** tách credentials, TLS verify bật, file secrets bảo vệ quyền, không chạy Python service bằng root nếu không cần.
- **NFR-05 Observable:** log reason codes, summary counters, có sample commands để kiểm tra `journalctl` và MQTT.
- **NFR-06 Performance:** báo throughput, accepted/rejected/forwarded, latency xử lý (`perf_counter`/monotonic duration), CPU và RAM; **benchmark VM không được đại diện là benchmark của Pi**.
- **NFR-07 Recovery:** restart Gateway process không làm mất cấu hình và replay state; có thể chạy lại tests mà không phá môi trường.

## 9. Ma trận Acceptance Tests (bắt buộc)

**Nguyên tắc:** `pytest -q` cho tests ứng dụng; integration/ACL/TLS chạy **broker thật**, không chỉ mock API. Tất cả assertions có evidence trong `.local/reports/`.

| Test ID | Kịch bản | Điều kiện PASS |
|---|---|---|
| AT-01 | Node 01 publish JSON hợp lệ | Receiver nhận **đúng 1** bản tin được forward, metadata đúng. |
| AT-02 | Node 02 publish JSON hợp lệ | Receiver nhận **đúng 1** bản tin với measurement ENS160. |
| AT-03 | Ẩn danh đăng nhập Local Broker | Không được quyền publish/subscribe dữ liệu Node. |
| AT-04 | Node 01 dùng sai password | Bị từ chối kết nối; không có uplink đến receiver. |
| AT-05 | Node 01 publish `node/node_02/data` | Broker ACL ngăn, không có bản tin đến Gateway/Receiver. |
| AT-06 | Node subscribe `node/+/data` | Không nhận dữ liệu Node khác theo ACL. |
| AT-07 | Payload ghi `node_02` trên topic `node/node_01/data` | `DEVICE_ID_MISMATCH`; không forward. |
| AT-08 | Unknown device ở topic | Không được cấp credential/ACL; kiểm tra bổ sung đường xử lý `UNKNOWN_DEVICE` bằng unit test. |
| AT-09 | JSON cú pháp sai | `INVALID_JSON`; không forward. |
| AT-10 | Thiếu trường / sai type / đo ngoài ngưỡng | `SCHEMA_INVALID`; không forward. |
| AT-11 | Field sensor không thuộc Node được gán | `SENSOR_FIELDS_NOT_ALLOWED`; không forward. |
| AT-12 | Payload >2048 bytes | `PAYLOAD_TOO_LARGE` hoặc chặn tại broker nếu đã cấu hình broker giới hạn; không forward. |
| AT-13 | Timestamp cũ >120s | `TIMESTAMP_OUT_OF_WINDOW`; không forward. |
| AT-14 | Timestamp tương lai >30s | `TIMESTAMP_OUT_OF_WINDOW`; không forward. |
| AT-15 | Cùng device+message_id gửi lại trong cửa sổ | Bản đầu được forward, bản thứ 2 `REPLAY_DETECTED` (gửi dưới ngưỡng rate limit). |
| AT-16 | Replay sau restart Processing service | Không forward lại bản đã chấp nhận; SQLite state tồn tại. |
| AT-17 | Burst vượt rate limit | Rejected by rate >0, accepted trong quota; **unit test dùng fake monotonic clock** cho token bucket. |
| AT-18 | Đồng thời 2 thiết bị, giới hạn riêng | Burst node_01 không tự động làm node_02 bị throttled. |
| AT-19 | TLS Server Broker chứng chỉ tin cậy | Gateway kết nối và forward thành công, verification bật. |
| AT-20 | TLS Server Broker sai CA/hostname | Gateway từ chối kết nối; không silently fallback plaintext. |
| AT-21 | Server Broker offline | Forward không bị báo thành công; có `FORWARD_FAILED/TIMEOUT`, service không crash vô hạn. |
| AT-22 | Service restart (và boot nếu được phép) | Service lên lại, cấu hình và log kiểm tra được. |
| AT-23 | Mock run theo seed | Danh mục tình huống, expected vs actual và counters khớp log. |
| AT-24 | Stress test với nhiều tần suất | Có CSV/JSON summary: send/receive/accept/reject/forward, throughput, latency, CPU, RAM; không áp ngưỡng Pi trên VM. |
| AT-25 | Dependency compatibility | Chạy đầy đủ suite với Python 3.13 trong VM; `pip check` đạt; lock/requirements lưu vào repo. |

**Lưu ý kiểm thử MQTT:** MQTT QoS 1 không tự bảo đảm một gói chỉ xuất hiện đúng một lần trong mọi tình huống. AT-01/02 dùng một lần publish có receiver idempotent/assert theo `message_id`, không tuyên bố exactly-once trong mọi lỗi mạng. Các bài test sử dụng message_id mới và timestamp hiện tại ở từng lần chạy.

## 10. Dữ liệu đầu ra và báo cáo

Codex phải tạo:

1. **Source code thực thi** cho Processing; các mock generators, receiver và tests.
2. **File cấu hình Mosquitto thực tế** cho hai instance (password + ACL, TLS mock server).
3. **Scripts cài đặt/chạy/kiểm thử**, hướng dẫn bật/tắt dịch vụ mà không làm hỏng dịch vụ VM sẵn có.
4. **Báo cáo kiểm thử** (`.local/reports/test-results.md`, JSON/CSV tùy nhu cầu) bao gồm các Test ID, PASS/FAIL/SKIP, lệnh đã chạy, môi trường, log đại diện.
5. **Báo cáo hiệu năng** với tần suất đầu vào, số message, accepted/rejected, forward confirmed, CPU/RAM và thống kê latency; cách đo và giới hạn rõ ràng.
6. **docs/DEPLOY_PI.md:** checklist copy source/cài venv/config/certificate/systemd và test smoke trên Pi, ghi rõ phần nào chưa xác thực trên Pi.
7. **Báo cáo cuối:** đã làm/chưa làm, blocker, thay đổi chính, package versions, cách chạy lại toàn bộ suite.

## 11. Kế hoạch triển khai giao Codex

- **Phase 0 — Discovery & safety:** đọc VM, Python/tooling, Mosquitto/ports/service, quyền sudo, snapshot status; hạn chế thay đổi hệ thống sẵn có.
- **Phase 1 — Environment:** Python 3.13 song song + venv; repo; config; hai Mosquitto instances, TLS test-only, ACL + xác nhận bằng tests.
- **Phase 2 — Processing:** parser/schema/identity/topic/ratelimit/anti-replay/logger/forwarder, mỗi module có unit test.
- **Phase 3 — Integration:** node simulators, mock receiver, integration tests với broker thật và TLS.
- **Phase 4 — Service & evidence:** systemd, kiểm tra restart, stress suite, báo cáo, hướng dẫn triển khai Pi.

**Definition of Done:** các Acceptance Tests thuộc phạm vi MVP đều PASS hoặc có **blocker ghi rõ và minh chứng**; không gọi dự án hoàn tất nếu còn test bắt buộc FAIL hoặc chưa được thực thi. Không được sửa tests để che lỗi.

## 12. Những giới hạn được ghi nhận

- Đây là **functional testbed**, không phải giả lập Wi-Fi, AP+STA hay CPU/SoC của Raspberry Pi.
- `device_id` trên payload không tự chứng minh danh tính; dựa trên local broker auth + ACL và kiểm tra topic/payload.
- Timestamp freshness yêu cầu đồng bộ thời gian ở ESP32 thật; cần phương án cung cấp thời gian và đánh giá sai số khi triển khai firmware.
- QoS 1 không tạo exactly-once end-to-end; nếu cần delivery guarantee qua đứt mạng, thêm SQLite outbox Phase 2.
- Benchmark x86 VM chỉ dùng so sánh và kiểm chứng logic, **không dùng thay kết quả đo trên Pi**.

## 13. Nguồn kỹ thuật cần đối chiếu khi triển khai

- Eclipse Mosquitto official configuration/manual: auth, ACL, listener, TLS.
- Eclipse Paho MQTT Python 2.x documentation: callback API, QoS 1, TLS/reconnect.
- Python 3.13 documentation: `venv`, `tomllib`, `sqlite3`, `logging`.
- Ubuntu developer documentation: nhiều phiên bản Python song song (`pyenv`).

**Quy tắc nguồn:** Codex xác minh version/syntax theo phiên bản phần mềm *đang cài*, không sao chép ví dụ cũ không tương thích.


## 14. Milestone 03 delivery extension

The authorized durable store-and-forward phase now replaces the historical MVP
outage policy in sections 6.1–6.3. Validation order, topics, MQTT 3.1.1/QoS 1,
TLS, JSON contract and security policies stay the same. Replay claim and durable
outbox insertion commit atomically; paced retry and restart recovery continue
without a Node retransmission. Only Server PUBACK permits removal. Capacity
refusal must not claim the UUID or evict accepted rows. Existing automatic-ACK,
clean-session ingress remains a documented pre-acceptance limitation. Confirm
Influx persistence separately. New acceptance cases cover count/byte/page/WAL
limits, SIGKILL transaction windows, uncertain acknowledgment, case replay,
restart/outage recovery and preserved downstream deduplication. Current
architecture, counters and test results are in DURABLE_OUTBOX_REPORT.md and
OUTBOX_CONFIGURATION.md; previous baseline results above remain historical.


---

# Annex: Original execution task

# Codex Execution Task — IoT Gateway Processing Testbed

## Background

The goal is to develop and verify the **same Python IoT Gateway processing code** that will later run on a Raspberry Pi Zero 2W (Debian 13, Python 3.13.5). Development environment: an existing VMware Ubuntu 26.04.1 LTS VM (system Python 3.14.4).

Read `docs/SRS.md`, `AGENTS.md`, `config/node_data.schema.json` and `config/common.toml` before proceeding.

## Your task

Build a reproducible project with:

1. Python 3.13 application virtual environment, without altering system Python.
2. Local Mosquitto broker with per-device password authentication and least-privilege ACL.
3. Mock ESP32 MQTT publishers generating normal, malformed, unauthorized (when broker test permits), replayed, stale, too-fast, and out-of-range data.
4. Gateway Processing pipeline: topic identity checks, JSON schema/field validation, rate limiting, timestamp freshness, SQLite-backed replay protection, structured logging and counters.
5. Second Mosquitto instance as mock Server Broker, with **verified TLS**, plus a mock receiver.
6. Verified QoS 1 forwarding of accepted messages to `gateway/forward` and no forwarding for rejected messages.
7. All SRS-mapped acceptance tests, unit and broker-backed integration/security tests, and reproducible stress tests.
8. Portable `systemd` unit, setup/run/test/report scripts and `docs/DEPLOY_PI.md`.
9. Final report with exact PASS/FAIL/SKIP/NOT RUN results and log evidence.

## Working style

- **Execute and validate**; do not stop after producing files or code.
- Work autonomously **within the authorized VM and repository**; inspect current services and avoid disrupting anything pre-existing.
- For each failure, debug and retest. After three meaningful unsuccessful fix attempts, record the blocker, then continue independent work; never claim the blocked requirement passed.
- Keep external effects confined to the disposable VM. Request required approval for operations outside granted permissions; do not try to circumvent access controls.
- Never hide failures by loosening tests, opening anonymous broker access or disabling TLS verification.
- Avoid Docker and unnecessary frameworks.

## Required final response

Provide: implementation summary, software/package versions, key paths and run commands, acceptance test matrix, test evidence locations, performance test methodology, known limitations, Raspberry Pi deployment delta, and outstanding blockers.

## Completion standard

Project is not complete until each required SRS acceptance test has been executed with a recorded result and no unresolved FAIL remains. Environment-dependent SKIP/BLOCKER must be explicitly described rather than counted as PASS.


---

# Annex: Original specification package notes

These package-distribution instructions are historical; use the root README for
current setup. Root AGENTS.md is now discoverable directly. The execution task
was merged above rather than kept as a duplicate standalone file.

# IoT Gateway Processing — Codex Implementation Specification

**Đây là bộ tài liệu giao việc**, chưa phải source code Gateway đã chạy hoặc kết quả kiểm thử.

## Thành phần

- `SRS.md`: Đặc tả chức năng, cấu trúc dữ liệu, cấu hình, tiêu chí nghiệm thu.
- `AGENTS.md`: Quy tắc triển khai, tự sửa lỗi, phạm vi quyền cho Codex.
- the original execution-task annex in `docs/SRS.md`: Nhiệm vụ tổng để dán/giao cho Codex.
- `config/node_data.schema.json`: Schema JSON của dữ liệu Node.
- `config/common.toml`: Các giá trị cấu hình chuẩn, không chứa secrets.
- `tests/fixtures/*.json`: Ví dụ payload dùng để hiểu schema (timestamp sẽ cũ nếu tái sử dụng trực tiếp).

## Cách sử dụng

1. Tạo một repository mới trong Ubuntu VM, chép toàn bộ các file ở đây vào root repo.
2. Tạo snapshot VM trước khi Codex thực hiện các thay đổi hệ thống có quyền root.
3. Mở Codex trong thư mục repo và giao nhiệm vụ trong the original execution-task annex in `docs/SRS.md`. Codex cần đọc `SRS.md` và `AGENTS.md` trước khi triển khai.
4. Sau khi Codex hoàn tất, kiểm tra `.local/reports/`, lệnh chạy lại tests và kết quả PASS/FAIL thực tế.
5. Sau khi testbed ổn định, triển khai cùng source code lên Raspberry Pi Zero 2W và chạy smoke tests trên Pi trước khi nghiệm thu hardware.

## Hai lưu ý kỹ thuật

- Ubuntu VM có Python 3.14.4 mặc định, nhưng ứng dụng **phải chạy bằng Python 3.13 trong venv riêng** để khớp Pi.
- Hai Mosquitto instances cùng VM mô phỏng local broker và Server broker; **không mô phỏng AP+STA hoặc cả Server backend**.
