# M17.3 · Phục hồi Consumer và kết luận kỹ thuật

**B15 PASS, 1/1 lượt chính thức.** Ngày 28/12/2026, baseline ff2e411, một nguồn giả lập, một tin hợp lệ M2, QoS 1. Chỉ Consumer của project thử nghiệm dừng sạch và khởi động lại. Trong [kế hoạch](M17_2_M17_3_PLAN.md), M17.2 có 6 lượt đã xác minh, M17.3 thêm 1 lượt. Tổng 7/7, không phát bù.

## B15 · Kết quả 01-m2-inbox

| Biên quan sát | Kết quả trên một tin | Chứng cứ riêng tương đối trong evidence/01-m2-inbox |
|---|---|---|
| Trước phát | SUBACK QoS 1, Inbox trống, truy vấn ban đầu 0 điểm | initial.broker, initial.csv, config.json, deployed.json |
| Gateway | 1 Outbox commit, 1 lần chuyển, 1 PUBACK, cleanup commit, pending 0 | before.gateway, before-pending.json |
| Consumer và Broker | 1 ACCEPTED, commit trước ACK theo trace. Broker gửi QoS 1 và ghi nhận PUBACK đúng MID từ Consumer | before.server, before.broker |
| Trước dừng | SQLite backup nhất quán, 1 hàng delivered=0, cách ly 0, 3 lần HTTP 503, 0 điểm | before.sqlite3, before.gate, before.csv, old.trace, old.status |
| Sau restart còn chặn ghi | Exit 0, cùng container và volume, PID và thời điểm khởi động mới. Cùng Client ID, CONNACK Session Present=1, SUBACK mới. Cùng hàng và nội dung pending, 0 điểm, thêm 2 HTTP 503 | old.json, stopped.json, new.json, reopened.sqlite3, reopened.broker, reopened.gate, reopened.csv |
| Sau mở ghi | 6 lần thử tổng cộng, 5 bị chặn tại proxy, 1 tới InfluxDB thành công HTTP 204 rồi commit delivered=1. Pending 0, cách ly 0, 1 hàng, 1 điểm, 0 lần nhận trùng | final.gate, final.broker, server-trace.jsonl, final.sqlite3, influx.csv |
| Đối chiếu | Cùng digest cả 6 body với dòng Inbox. Khớp thiết bị, UUID nguồn, thời gian điểm, timestamp nguồn, processed_at, tập trường, kiểu và giá trị đo. Publisher đã thoát trước dừng, không phát lại | publisher.jsonl, gateway-trace.jsonl, phases.jsonl, gateway-preserved-pending.json |

Bộ điều phối tái sử dụng M2, scheduler, ngưỡng bảo vệ và verifier M17.2. Proxy trong mạng Compose riêng trả 503 chỉ cho POST ghi, chuyển truy vấn tới InfluxDB. Broker thử nghiệm bật log gói. Consumer cập nhật trạng thái mỗi giây. Các cổng dựa trên truy vấn, trace và snapshot. Sau khi mở ghi, mất **3,735 s** tới lúc quan sát đã xả và truy vấn được điểm, trong giới hạn 90 s. Đây là thời gian quan sát gồm cả chi phí kiểm tra. Dựng điều kiện 8,121 s, restart đến mở ghi 3,827 s. Broker, InfluxDB và proxy giữ nguyên container, PID và mốc khởi động.

Hai lần chuẩn bị có 0 tin phát. Kiểm tra đầu tiên bắt cả container M15 đã dừng. Lần thứ hai dừng trước phát do kiểm tra thư mục lưu chứng cứ của harness. Giữ cả hai hồ sơ. Lượt có phát mất 61,701 s gồm kiểm tra và thu hồi, cộng hai lần chuẩn bị là 114,009 s, không tính khoảng nghỉ. Kết quả thu ban đầu FAIL vì verifier so toàn bộ tuple Consumer gồm cả PID và thời điểm khởi động. Kiểm lại ngoại tuyến yêu cầu cùng container, khác PID và thời điểm khởi động. Ba dịch vụ còn lại phải khớp cả tuple. Giữ summary ban đầu và biên bản PASS riêng. Bốn ca kiểm âm đã loại dữ liệu giả định PID cũ, thiếu PUBACK tại Broker, thiếu điểm hoặc lặp ghi thành công.

Đã kiểm tra thu hồi project, volume, unit và thư mục tạm riêng. Cả 12 mẫu giám sát Server production đều khỏe, 22 mẫu Pi có pending production bằng 0. Trước và sau lượt, production khỏe, Outbox và Inbox production trống.

## B10 · Ranh giới giao nhận

- [Outbox và MQTT](m17_1_reliability.md) cho phép Gateway xóa sau PUBACK từ Broker. ACK trên kết nối này xác nhận chặng uplink. Ở B15, cleanup đã xong trong lúc đích ghi vẫn trống.
- [B16](../M16/broker.csv) kiểm một lần dừng sạch Broker khi Gateway đã cleanup và Inbox chưa nhận. Có state Broker, một ACCEPTED và một lần chống trùng tại đích. Restart sạch có lưu trạng thái khác với crash hoặc mất điện.
- B15 xác nhận Broker **đã nhận** ACK của subscriber bằng log đúng Client ID và MID. Sau restart không có PUBLISH thứ hai tới Consumer. Hàng SQLite đã commit trên volume cũ là nguồn retry khi ghi HTTP khả dụng trở lại.
- HTTP 204, delivered commit và đọc lại InfluxDB là ba mốc riêng. Trong lượt này chỉ một request đến DB. Cửa sổ giữa HTTP thành công và commit delivered vẫn có nguy cơ ghi lặp. Một điểm cuối không chứng minh số lần ghi. B10 giữ PARTIAL cho độ bền ngoài hai lần dừng sạch, chưa xác minh mất điện hoặc exactly-once đầu cuối.

## Ma trận cuối B01–B22

19 DONE trong phạm vi đã kiểm, 3 PARTIAL. Chỉ B15 đổi trạng thái so với [M17.2](M17_2_REPORT.md). Giữ nguyên các ma trận gốc.

| Mục | Trạng thái | Nguồn, kết luận dùng trong luận văn và giới hạn |
|---|---|---|
| B01 | PARTIAL | [Provenance](m17_1_provenance.csv). Khớp 33/33 ID M11 thiếu nguồn trong 7 ZIP M11, rà log triển khai có mục tiêu. 0 lượt bổ sung đủ commit, image và hash cấu hình hiệu lực. Cấu hình chung không chứng thực từng lượt. |
| B02 | DONE | [Các cặp](m17_2_pairs.csv). Noisy cùng vỏ giảm 43,17% payload, Clean bằng nhau. Chỉ hai tải đã đo. |
| B03 | DONE | [Scheduler](m17_2_scheduler.csv). 508/575 khoảng, M1 tính sau gửi, M2 từ đầu lần thử. Một cặp kiểm cơ chế. |
| B04 | DONE | [M14](../M14/m14_pairs.csv). 18 cặp cùng thiết kế trong 20 giao tập. |
| B05 | DONE | [Mạng](m17_2_cost.csv). Noisy giảm 46,81% IPv4 khi phát, có ảnh hưởng TCP/TLS. Phân biệt phiên và đến hoàn tất. |
| B06 | DONE | [CPU](m17_2_cpu.csv). 6 lượt tách host, PID, cgroup, gồm tải nền và lệch mẫu. |
| B07 | DONE | [Tài nguyên M15](../M15/m15_resources.csv). Tách RSS và cgroup, chỉ theo mẫu. |
| B08 | DONE | [Biên](m17_2_boundaries.csv). Giới hạn đồng hồ liên máy, chu kỳ lịch dùng clock đơn điệu trên Pi. |
| B09 | PARTIAL | [Đối soát](m17_1_reconciliation.csv). 35-a1 còn 102 UUID chưa rõ kết cục gốc. 05-a1 phục hồi thủ công 72 UUID, loại khỏi tự phục hồi. Replay ở sink riêng, chưa có hiện vật gốc bổ sung. |
| B10 | PARTIAL | [Ma trận giao nhận](m17_1_reliability.md) và hai biên B15/B16 trên đây. |
| B11 | DONE | [Đối chứng](m17_2_pairs.csv). Khớp 120/60 khung chung Clean/Noisy, không ngoại suy Mixed. |
| B12 | DONE | [M15](../M15/m15_live_pairs.csv). Năm cặp A–E, phạm vi theo cặp. |
| B13 | DONE | [M15](../M15/m15_evidence_index.csv). 07–12 có một lượt mỗi ô tải dài. |
| B14 | DONE | [M15](../M15/m15_resources.csv). 12 lượt đo đồng thời trong cửa sổ quan sát. |
| B15 | DONE | Bảng 01-m2-inbox, một restart sạch sau commit trước ghi thành công. |
| B16 | DONE | [Broker](../M16/broker.csv). Một dừng sạch khi Consumer bị tạm ngưng. |
| B17 | DONE | [Node](../M16/node.csv). Một thiết bị thật trong phiên cũ. |
| B18 | DONE | [Nối lại](../M16/node.csv). Một lần ngắt riêng Node. |
| B19 | DONE | [Kiểm chứng](../M16/README.md). Giữ lần lỗi, đối soát theo manifest từng mốc. |
| B20 | DONE | [Hình đã bàn giao](../M16/README.md). Giữ phạm vi từng hình. |
| B21 | DONE | [Manifest](SHA256SUMS) bao phủ hồ sơ M17 công khai. Raw ở kho riêng. |
| B22 | DONE | [Kế hoạch](M17_2_M17_3_PLAN.md) và báo cáo này đóng phạm vi triển khai kỹ thuật. |

## Chỉ mục và tái lập

Kho riêng đồng cấp DATN-evidence/M17-3. audit.json lưu kiểm tra B01. preflight-01 và setup-02 lưu hai lần dừng trước phát. flight, postflight và evidence/production-watch-continuation.jsonl lưu giám sát. as-run.py giữ bản điều phối với phép kiểm ban đầu, campaign.log và evidence/01-m2-inbox/summary.json giữ lỗi gốc. adjudication.json là phán quyết sau đối soát. EVIDENCE.sha256 bao phủ 170 tệp, SHA-256 của manifest là `5674f024afa099f87ebb2f1f10c47d32bf6f2d19a077fb4306cfb5fd2afbb54b`.

Từ gốc repo, chạy `python3 -B docs/M17/control/recovery.py` để kiểm ngoại tuyến với tools riêng của M17-2 và dữ liệu M17-3. Xác minh bằng `sha256sum --quiet -c docs/M17/SHA256SUMS` tại repo và `sha256sum --quiet -c EVIDENCE.sha256` tại từng kho riêng M17-2, M17-3. [Proxy](control/gate.py) chỉ thuộc stack thử nghiệm. Không thay đổi thuật toán production.
