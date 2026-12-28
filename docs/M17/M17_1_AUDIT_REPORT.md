# M17.1 · Kiểm toán ngoại tuyến và chi phí

**Đã hoàn tất kiểm toán. Cả năm mục còn PARTIAL.** Có thêm biên hoàn thành cho 12 lượt, CPU cgroup Pi và đối chiếu trực tiếp bản sao Outbox sự cố. Giới hạn lớn nhất còn lại là nhiều lượt M11 thiếu cấu hình hiệu lực, số đo CPU không bao phủ toàn máy và lịch sử giao nhận có khoảng trống.

Đầu phiên, main không có thay đổi ở các tệp Git theo dõi. HEAD, origin/main và main từ xa cùng `f528169104176d560cb5e01359f517cf88659c71`. Đã kiểm tra Gateway/AGENTS.md trước khi lập hồ sơ. Giữ riêng năm tệp chưa theo dõi từ M14, M15 và Chương 4. Phạm vi Chương 4 đối chiếu [chỉ mục hình](../chapter4/FIGURE_INDEX.md) và [thuyết minh](../chapter4/README.md). Giữ mốc dữ liệu của hình cũ.

Mốc kết quả trước đây được đọc cùng [kiểm toán M14](../M14/M14_AUDIT_REPORT.md), [báo cáo M15](../M15/M15_EXPERIMENT_REPORT.md), [bàn giao](../M15/M15_M16_HANDOVER.md) và [đối chiếu M16](../M16/README.md). Với mô hình M1/M2, nhãn cohort, epoch và mẫu đối chứng lấy từ config.json chứ không xác lập theo tên thư mục.

## B01 · Phiên bản và đối chứng

[Ma trận từng lượt](m17_1_provenance.csv) dùng attempt làm khóa chính. 51 lượt tính chi phí gồm 32 M11, 6 M12, 1 M13 theo [M14](../M14/m14_runs.csv) và 12 M15 theo [chỉ mục](../M15/m15_evidence_index.csv). Thêm M12 07/08, M15 13 và hai lượt bị ngắt của B09, tổng 56. Nhãn aborted tách phép thử bị hủy khỏi lượt thay thế. Đọc scenario cùng id, tốc độ mỗi thiết bị nhân số thiết bị, warm và offer tính bằng giây. Ô rỗng là thiếu hoặc không áp dụng.

- M11 có lịch và ID thực thi theo config.json, trace và ledger. Bản benchmark chung trong results/m11/benchmark-config.json khai báo aac682a9. Thiếu bằng chứng đồng nhất revision, image và cấu hình trước phát cho từng lượt M11. Giữ trống 33 hàng, kể cả 35-a1. Tag kết quả trỏ đến commit ca13aa4 theo đối chiếu từ xa và cây results/ không có diff với baseline M16. Tag chứng thực bản phát hành dữ liệu.
- 23/56 có commit, tree, image Consumer cùng SHA-256 bản cấu hình Gateway hiệu lực trước phát. Đọc config.json, before-publish-effective-config.json và before-publish-source-verification.txt tại source trong kho riêng. Trong 51 lượt chi phí có 19 bộ này. M0/M1 dùng aac682a9, M2 ce021a55 trong các bộ xác nhận. ID gốc của snapshot có thể khác chuỗi đã biên tập trong báo cáo. Không gán lại SHA theo HEAD. Kết quả OK được ghi lúc đo. Chưa thể suy ra image Broker, Influx và toàn bộ tham số runtime từ image Consumer.
- 23 cấu hình ghi QoS 1 hai phía, timeout PUBACK uplink 10 s, Outbox 10 tin/s, retry 1–16 s, bucket 5 token/s, burst 10. Cột start_pacing ghi giá trị có mặt trong JSON, chỉ M2 bật. Tham số Gateway trong cấu hình M0 không xác nhận quota ở Server. Xem [đường mã và biên ACK](m17_1_reliability.md).
- M15 01–12 khớp attempt, commit, image và PASS với chỉ mục. [Cặp M14](../M14/m14_pairs.csv) có 18/20 so được trong thiết kế, loại Noisy 3 khác cohort và M13/M12 khác epoch. Sweep-12 chỉ chung 495. A 03/04 và B 06/05, C 01/02, D 04/03, E 05/06 theo thứ tự M1/M2 ở [cặp M15](../M15/m15_live_pairs.csv). Tải dài M1/M2 là 08/07, 09/10, 12/11. Không gộp epoch hay coi UUID lặp là lần lặp độc lập.
- B17–18 dùng chung phiên physical của live99, một ESP32-C3 firmware 1.3.0, 291 + 30 tin theo [node.csv](../M16/node.csv), source.jsonl và verification.json. Thiếu ánh xạ image đầy đủ của toàn chuỗi thật. Phiên cùng tải cô lập không tạo thêm một cặp chi phí. Lịch sử M15 01–12 gồm 12 hoàn tất, 3 ngắt sau khi bắt đầu và 1 chỉ setup. Giữ [ngoại lệ M14](../M14/m14_attempts.csv) và [bàn giao M15](../M15/M15_M16_HANDOVER.md).

## B05 · IPv4 hai chiều

[Bảng chi phí](m17_1_cost.csv) nối run với id. Pi wlan0, IPv4 TCP giữa hai host Pi và Broker thử trên cổng 18887, up từ Pi, down ngược lại. capture-command.txt và capture.txt xác nhận bộ lọc và 0 gói rơi tại kernel trong 51 lượt. Cộng chiều dài IP, gồm TCP ACK, TLS, truyền lại và điều khiển. Không đo vô tuyến, toàn NIC hay tuyến Node. Đối chiếu traffic-results M11, ip-headers.csv M12–15 và [mạng M15](../M15/m15_network.csv). Đơn vị B là byte.

| Cửa sổ | Biên và mẫu số | Giới hạn |
|---|---|---|
| all | Từ đầu đến cuối capture, gồm idle, warm, offer và drain. Chia full_unique có cả warm | Có thiết lập và chờ, thời lượng khác nhau |
| offer | [scheduled + warm, + offer_s), chia số phát hoặc số UUID cohort lưu cuối cùng | Có thể chở tin warm và bỏ sót lưu lượng xả. stored là kết quả sau xả |
| work, 12 M15 | Từ đầu offer đến mốc muộn hơn giữa cleanup cuối và Inbox delivered commit cuối, gồm cả hai biên. Chia stored khi offered = accepted = stored | Mốc quan sát hoàn tất, có thể còn warm tồn, không phải phân bổ gói theo UUID |

UTC ns từ lịch monotonic Publisher quy sang UTC Pi. M11 dùng pha đã tổng hợp, M12–13 và M15 ghi start_ns, end_ns. commit_ns trước drain_settled, có đủ số định danh đã giao gồm warm. Kiểm lại cả hai chiều all và offer khớp bảng gốc. clock_ms là biên liên máy của từng lượt. Dịch riêng cutoff ± biên đó cho thay đổi từ −edge_before_B đến +edge_after_B (biên bảo thủ trên gói đã bắt). 12 lượt có 0–603 B trước, 0 B sau. Không bao quát jitter đánh dấu đầu, sai số UTC nội máy hay gói ngoài bộ lọc. Chưa chứng minh biên hoàn thành đồng nhất cho 39 lượt cũ.

| Nhóm | Cặp | UUID lưu/360 mỗi bên | Giảm trung vị offer M1 so M0 | Giảm trung vị all |
|---|---:|---:|---:|---:|
| Clean | 3 | 360 | 17,78% | 18,10% |
| Mixed | 3 | 270 | 35,21% | 30,74% |
| Noisy | 2 | 180 | 53,73% | 43,59% |

Mỗi cặp dùng 100 × (1 − M1/M0). Clean 3 cùng 221.040 B nguồn, chuyển 336.960/262.080 B, IP offer 428.186/352.070 B. Chênh lệch vẫn có khi không loại tin. Mixed và Noisy bao gồm cả quyết định lọc và thay đổi vỏ. source_offer_B đếm occurrence, forward_offer_B và envelope_delta_B theo lần thử gắn digest gồm retry, theo [M14](../M14/M14_AUDIT_REPORT.md). Không trừ payload khác cửa sổ để ước lượng overhead TLS hay hiệu quả riêng của lọc. B02/B11 nằm trong kế hoạch chờ duyệt.

| M15, cùng đầu ra | IPv4 offer B/tin phát | Tới commit B/tin lưu | Cả capture B/UUID gồm warm |
|---|---:|---:|---:|
| M1 C–E, 600 + 150 | 643,897 | 735,315 | 726,220 |
| M2 C–E, 600 + 150 | 700,572 | 722,427 | 727,340 |
| 12 M1, 9.000 + 150 | 646,990 | 722,301 | 721,821 |
| 11 M2, 9.000 + 150 | 699,863 | 725,310 | 725,666 |

C–E là trung vị riêng từng mô hình, mỗi cột có ba lượt. 11/12 là một cặp 900 s ở 10 tin/s. M1/M2 dùng 6.500.710/6.527.792 B tới commit sau 1.003,13/932,38 s từ đầu offer. Mức chênh chi phí thu hẹp sau xả. Chênh thời gian hoàn tất và nhịp gửi ảnh hưởng lượng byte nằm trong offer. Chưa đủ lập thứ hạng chi phí phổ quát.

Đối với M11, stored là số UUID khớp đích trong cohort, accepted là số quyết định chấp nhận ở nơi xử lý. Từ chối trùng nội dung khác với gói TCP lặp. Tại 11/12, offered = accepted = stored = 9.000. Mỗi lần có đúng 9.150 UUID kể cả warm. Cửa sổ work bắt đầu sau warm. Các tỷ lệ có thể nhỏ hơn hoặc lớn hơn tỷ lệ toàn capture vì mẫu số khác nhau.

## B06 · CPU theo phạm vi

[195 dòng CPU](m17_1_cpu.csv) dùng giây CPU, giây monotonic thực và 100 × CPU-s / giây mẫu cho một lõi. Không cộng các dòng PID, cgroup và máy. Phạm vi phụ thuộc host, role, window và PID.

- M14 dùng Python Gateway theo ticks user + system, 36/39 cửa sổ PID bao trùm nguồn đầu đến HTTP cuối. Bỏ tỷ số ở sweep-two-1-m0, M13 01 và M12 06. Xem [runs](../M14/m14_runs.csv). PID rỗng khi bảng gốc chỉ lưu kết quả đã chọn. RSS KiB theo PID, cgroup M14 là max memory.current và M15 là memory.peak theo [analyze.py](../M16/analyze.py).
- 144 dòng [resources](../M15/m15_resources.csv) cho Pi bash, mosquitto, python và Ubuntu mosquitto, python Consumer, influxd. full là đầu–cuối PID được quan sát, có idle, warm và drain. Chia cho số UUID toàn phiên để mô tả chi phí cửa sổ mẫu. offer chỉ lấy mẫu bên trong cửa sổ, không chia cho toàn cohort. Kiểm tick Pi tăng không giảm và khớp từng thành phần, Server dùng số đã xác minh M16. Thiếu biên trái/phải trên Python Pi lần lượt 2,973–4,877 s và 0,541–4,755 s. Để trống biên chưa kiểm độc lập.
- 12 dòng service_cgroup lấy chênh usage_usec trong cpu.stat cùng cgroup Pi, kiểm đồng nhất nhóm tiến trình, bộ đếm tăng và tách user_usec/system_usec. to_commit_inner lấy hai mẫu nằm trong biên work, left_ms và right_ms ghi phần thiếu. Không thấy reset tại các điểm đã kiểm. Cgroup chứa cả Gateway và Broker cục bộ. Không cộng lại PID. cgroup_peak_bytes ở dòng PID có thể lặp. Không có chuỗi /proc/stat toàn thiết bị đủ biên trong pi-samples, server-samples đã dùng. Áp lực CPU hay % PID không cho tổng CPU máy.

| 10 tin/s | Python Pi offer CPU-s / giây mẫu | Python full CPU-s / UUID cả phiên | Cgroup Pi CPU-s / giây trong work | % một lõi cgroup |
|---|---:|---:|---:|---:|
| 12 M1 | 157,04 / 893,30 | 167,32 / 9.150 | 167,569 / 997,57 | 16,80 |
| 11 M2 | 159,87 / 896,48 | 166,21 / 9.150 | 166,113 / 928,31 | 17,89 |

Python full tương ứng 18,29 và 18,17 ms CPU/UUID. Cgroup thiếu 2,97 + 2,59 s ở 12 và 2,97 + 1,09 s ở 11. Các cửa sổ không lồng hoàn toàn. Chỉ dùng mô tả chi phí tiến trình quan sát. Chưa quy đổi điện năng hay toàn thiết bị.

Nguồn kiểm trực tiếp là pi-samples.jsonl (hoặc gzip), cpu.stat và resource theo PID. user_cpu_s / system_cpu_s tính bằng giây. usage_usec độc lập có thể lệch tổng hai thành phần do kế toán kernel. Giữ sai lệch tuyệt đối dưới 0,01 s trong 12 cửa sổ. Bỏ tỷ số của cửa sổ nội suy thiếu biên. Không phát hiện reset ở PID Pi M15 hay cgroup theo các mẫu liên tiếp. Với dữ liệu cũ, M14 chỉ chứng thực chênh đầu và cuối.

## B09 · Truy vết phiên bị ngắt

[Đối soát](m17_1_reconciliation.csv) nối theo attempt và định danh, kiểm occurrence, nội dung valid theo oracle, PUBACK nguồn, quyết định, Outbox, trace, SQLite Inbox và export Influx. SQLite đọc qua bản sao tạm kèm WAL. Mỗi phần tử trong hai nhóm có đúng một lần phát và commit, không thấy attempt uplink, xác nhận, cleanup, server commit, Inbox, delivered hay Influx gốc. Số 0 biểu thị không quan sát được. Không thể kết luận không có gói ngoài trace hoặc không có trùng về sau.

| Run bị ngắt | Phát gồm warm | Từ chối quota | Commit | Đã lưu gốc | Còn phải giải thích |
|---|---:|---:|---:|---:|---|
| M11 35-a1 | 1.492 | 0 | 1.492 | 1.390 | 102 chưa rõ |
| M12 05-a1 | 661 | 31 | 630 | 558 | 72 phục hồi thủ công |

35-a1 có gateway-final.json đếm 114 pending và 1.378 confirmed, trong khi trace ghi 1.390 cleanup. Hai mốc khác nhau. Thiếu snapshot Outbox định danh cùng mốc trước reset. Khớp replay-source của G10 chỉ chứng minh khả năng phát lại sang đích riêng. 05-a1 khớp 72/72 giữa SQLite incident-05 đã kiểm hash, pending-outbox và lần thử trong pending-recovery. DB sau phục hồi đã xả không thay được bản sao sự cố. Không có căn cứ nâng số tự phục hồi. Kế thừa [2.153 bản ghi gộp](../M16/history_counts.csv) và đối chiếu sink riêng từ M14. Ledger chi tiết giữ riêng. Cần backup, log Broker và ảnh đích đúng kỳ để phân loại tiếp. Thử mới không thể đổi lịch sử.

Phạm vi truy vấn gốc là influx.csv, inbox.json, server-trace và bản sao SQLite Inbox (*.sqlite3 kèm WAL) trong đúng thư mục aborted. M11 dùng replay-source và export G10, M12 dùng historical-aborted/incident-05 và pending-recovery/original-timestamp-influx.csv. Lượt đích kiểm riêng. Trạng thái 0 lần thử chuyển tiếp trong trace được kiểm theo cả khóa ứng dụng lẫn occurrence. Không thấy hàng Inbox trùng của nhóm chưa giải quyết trong bản chụp.

## Ma trận M17

Đối chiếu [ma trận M16](../M16/README.md) tại baseline. DONE giữ phạm vi đã nghiệm thu. Hai dòng chưa xác minh vẫn là B11 và B15. Cột cuối chỉ nguồn hoặc phép kiểm còn thiếu.

| ID | M17 | Nguồn và giới hạn |
|---|---|---|
| B01 | PARTIAL | 23/56 đủ snapshot Gateway, thiếu M11 |
| B02 | PARTIAL | M14 composition, chung kế hoạch B11 |
| B03 | PARTIAL | M12 03–06, thiếu mốc M1 cùng định nghĩa |
| B04 | DONE | M14 pairs, 18 cặp theo thiết kế |
| B05 | PARTIAL | 51 lượt hai chiều, 12 mốc hoàn tất, thiếu biên cùng vỏ |
| B06 | PARTIAL | 12 cgroup, thiếu toàn thiết bị |
| B07 | DONE | M14 và M15 resources, tách RSS |
| B08 | DONE | M14 và M15, biên từng run trong cost |
| B09 | PARTIAL | 102 gốc chưa rõ, 72 thủ công |
| B10 | PARTIAL | [Ma trận giao nhận](m17_1_reliability.md), thiếu B15 |
| B11 | NOT VERIFIED | 0 cặp đồng nhất vỏ |
| B12 | DONE | A–E, 5 cặp |
| B13 | DONE | 07–12, mỗi ô một lượt |
| B14 | DONE | M15, 12 lượt đồng thời |
| B15 | NOT VERIFIED | 0 lần restart Consumer |
| B16 | DONE | M16 broker.csv, một stop/start sạch |
| B17 | DONE | M16 node.csv, một Node |
| B18 | DONE | Cùng phiên B17, một lần nối lại |
| B19 | DONE | M16 validate, giữ cả lần hỏng |
| B20 | DONE | Chỉ mục hình Chương 4 tại baseline |
| B21 | DONE | Gói M16 và SHA256SUMS |
| B22 | DONE | Bàn giao M16, cập nhật bằng kế hoạch M17 |

## Tái lập

Từ gốc repo, Python 3 bình thường, bật assert. Đặt DATN-evidence cạnh repo, dùng bản gốc riêng và bảng lịch sử cục bộ docs/M14/m14_history.csv do M14 xuất. Không phát hành bảng dòng đó. Chạy trên bản sao làm việc để tái tạo bốn CSV.

```sh
python3 -B docs/M17/audit.py
sha256sum -c docs/M17/SHA256SUMS
```

Các cột rỗng không phải 0. M11–13 đọc từ Gateway/.local/reports, M15 từ M15-Lite/live99/evidence. Đã đối chiếu manifest results/SHA256SUMS, M16 SHA256SUMS và 105 tệp chọn theo run trong LIVE.sha256 của M15. Mã đọc các bảng đã xác minh và mở lại đúng phần trace, counter, header và snapshot cần đối chiếu. M16 là bước tổng hợp, không phát sinh lượt mới. [Kế hoạch chờ duyệt](M17_2_M17_3_PLAN.md).
