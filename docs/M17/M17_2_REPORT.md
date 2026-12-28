# M17.2 — Đối chứng cùng vỏ và kiểm chứng lịch chuyển tiếp

Ngày 28/12/2026, baseline 4f953ce. Theo [kế hoạch](M17_2_M17_3_PLAN.md), 6/6 lượt VERIFIED, mỗi lượt một attempt, 0 bị loại, 0 chạy bù. Cohort chính lưu đúng 1.560 UUID trên 1.680 occurrence phát. Tính cả warmup có 2.100 occurrence và 1.980 UUID lưu theo lượt. Hai lần dừng kiểm tra ngoại tuyến ở 04 (byte UTF-8 lỗi có chủ đích) và 05 (đọc nhầm trường cleanup) được giải quyết bằng đối chiếu byte gốc và sự kiện commit. Giữ cả kết quả kiểm tra ban đầu và phán quyết cuối trong [index](m17_2_index.csv).

## B02/B11 và B05

Mỗi lượt có 15 s làm nóng riêng và 60 s phát. Bảng dùng số tin của cohort chính. IPv4 hai chiều trên wlan0 tới broker cô lập gồm cả ACK và TLS. Cột công việc tính từ đầu phát đến mốc cuối giữa cleanup và delivered, có thể gồm xử lý tồn warmup. Mốc cuối có thể sớm hơn giây 60. Toàn capture gồm cả kết nối, warmup và phần đuôi.

| Lượt | Phát | Chuyển | Lưu | Payload chuyển B | IPv4 phát B | IPv4 công việc B | B/UUID công việc | Toàn capture B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|01 M0 Clean|120|120|120|114891|143251|143251|1193,76|184842|
|02 M1 Clean|120|120|120|114891|147433|147433|1228,61|189024|
|03 M1 Noisy|120|60|60|56943|71249|71249|1187,48|114432|
|04 M0 Noisy|120|120|60|100203|133943|133943|2232,38|175534|
|05 M1|600|600|600|292500|373802|456230|760,38|561079|
|06 M2|600|600|600|292500|419393|450634|751,06|559161|

01–04 dùng một thiết bị 2 tin/s, QoS 1, TLS, không nén. Overlay thử nghiệm giữ raw kèm dấu thời gian có độ dài cố định và metadata nhận diện. M0 xét ở Server, M1 xét tại Pi và phục hồi bản ghi hợp lệ trước đường ghi chung. So fixture theo thứ tự và thời gian tương đối, giữ byte lỗi, kiểm độ dài và digest sau chuẩn hóa trường thời gian và định danh phiên. Khớp cả 150 occurrence/cặp gồm warmup, 120 và 60 khung được nhận chung trong cohort.

Clean cùng 73.680 B nguồn, chênh IPv4 M1 +4.182 B, trong đó chênh byte lặp dải sequence TCP là 4.026 B. Noisy cùng 58.992 B nguồn, mỗi lượt loại 24 JSON/UTF-8 lỗi, 12 sai schema, 12 sai thiết bị và 12 replay, không vượt quota. M1 giảm đúng 43.260 B payload (43,17%) tương ứng 60 khung bị lọc. IPv4 giảm 62.694 B (46,81%), từ 1.116,19 xuống 593,74 B/tin phát. Phần chênh còn lại gồm tác động TCP/TLS và đường truyền. Không trừ nền Clean như hằng số hoặc ngoại suy sang Mixed và vỏ lịch sử.

Xem [cặp](m17_2_pairs.csv), [chi phí](m17_2_cost.csv) và [biên](m17_2_boundaries.csv). Không rơi gói capture hoặc retry ứng dụng. Dải sequence lặp chỉ là chỉ báo TCP.

## B03

05/06 dùng hai nguồn 5 tin/s, quota 5, burst 10, cap 10 lần thử/s. Cùng hook monotonic ns trước Paho publish, tách chờ info cũ, callback PUBACK và commit cleanup. Callback quan sát ACK tại client. Chi phí hook trên Pi chưa tách riêng. Chỉ ghép chu kỳ liên tiếp trong cửa sổ phát có việc liên tục, loại retry, reconnect và khoảng trống việc. Không có khoảng bị loại trong 508/575 khoảng nội cửa sổ. Mỗi lượt kiểm 749 deadline gồm cả warmup và drain.

| Lượt | Attempt/s | Xác nhận/s | p50/p95 inter-publish ms | p50 chờ ACK ms | Tồn đầu → cuối phát | Đến xả xong s |
|---|---:|---:|---:|---:|---:|---:|
|05|8,483|8,483|106,223 / 158,243|4,724|17 → 108|73,259|
|06|9,600|9,583|100,914 / 102,532|4,458|17 → 41|64,546|

M1 đặt hạn sau khi thao tác gửi hoàn tất cộng 100 ms. M2 tính từ đầu lần thử cộng 100 ms, có 14 chu kỳ worker còn bận khi quá hạn. Mỗi lượt xả hết 600 tin chính. M2 dùng thêm 45.591 B trong 60 s nhưng giảm 5.596 B đến hoàn tất. Một cặp xác nhận cơ chế, chưa xác lập thông lượng bền vững 10 tin/s hay biến thiên quần thể. Xem [phân vị](m17_2_scheduler.csv), [tốc độ](m17_2_pacing.csv) và [Outbox](m17_2_queues.csv).

## B01/B06 và an toàn

[Ma trận](m17_2_matrix.csv) gắn revision, hash overlay, cấu hình và image với từng lượt. [CPU](m17_2_cpu.csv) tách PID theo starttime, cgroup và toàn máy theo boot ID. Lấy hiệu counter giữa hai mẫu phía trong cửa sổ, báo lệch biên, chia CPU-s cho thời gian quan sát để tính tỷ lệ một lõi, chia tiếp cho bốn lõi để tính tỷ lệ máy. Busy gồm user, nice, system, irq, softirq, tách idle, iowait, steal và tránh cộng lại guest. Không cộng phạm vi chồng lấn.

Theo thứ tự 01–06, CPU-s toàn Pi trong cửa sổ công việc là 12,38 / 14,62 / 14,37 / 12,78 / 25,62 / 24,48. Python Gateway 05/06 dùng 17,30 / 18,37 ms CPU trên mỗi UUID lưu. Sai lệch mẫu và tải nền giới hạn khả năng quy chi phí cho thuật toán.

[Thời gian](m17_2_timing.csv) cộng setup đến cleanup từng lượt khoảng 12 phút 29 giây. Mỗi lượt vượt 120 s khi tính cả dựng và tháo stack từ 1,49 đến 11,01 s. Từ publisher tới archive đều dưới 105 s. Có khoảng nghỉ giữa hai nhóm khi stack đã thu hồi. [Giám sát](m17_2_health.csv) ghi nhận hàng đợi production bằng 0 tại các mẫu, đã thu hồi tài nguyên cô lập. Chưa thực hiện M17.3.

## Ma trận kế thừa M17.1

| Trạng thái | Task và phạm vi |
|---|---|
| DONE | B02, B11 cho hai cặp cùng vỏ, B03 cho cơ chế, B05 và B06 cho sáu lượt có biên và counter |
| DONE kế thừa | B04, B07, B08, B12–B14, B16–B22 |
| PARTIAL | B01 thiếu provenance lịch sử, B09 còn 102 UUID chưa rõ và 72 phục hồi thủ công, B10 chờ B15 |
| NOT VERIFIED | B15 chờ M17.3 với điều kiện trong kế hoạch |

## Tái lập ngoại tuyến

Dùng kho riêng DATN-evidence/M17-2 ngang cấp repo, giữ tools và evidence theo run. Kiểm tra tại đó bằng `sha256sum --quiet -c EVIDENCE.sha256` (548 tệp, SHA-256 manifest `7458a2dd075f35e761af0683287d171936ee8781e5f0eca0f364aae21d507f55`). initial-index.sha256 lưu bản đầu khi log kiểm chỉ mục còn đang ghi. Từ gốc repo chạy `python3 -B docs/M17/control/tabulate.py` rồi `python3 -B docs/M17/control/index.py` và `sha256sum -c docs/M17/SHA256SUMS`. Giữ assertion bật. Chỉ dùng hai điểm vào ngoại tuyến này để tái lập bảng.
