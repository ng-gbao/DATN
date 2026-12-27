# M16 · Bàn giao kỹ thuật Chương 4 và 5

**Kết luận cho bản thảo:** Trong cả năm cặp ngắn ở 10 tin/s, M2 cho p95 thấp hơn M1. Ở 9 tin/s trong 900 s, M2 kết thúc không tăng tồn, M1 tăng 91 tin. Ở 10 tin/s cả hai tích hàng. M2 cải tiến cách cài đặt lịch chuyển tiếp, lấy mốc bắt đầu lần gửi để tính khoảng cách giữa các lần thử. Trần cấu hình 10 tin/s chưa bảo đảm thông lượng bền vững 10 tin/s.

Đơn vị lặp là **cặp lượt chạy**. Dùng A–B của M12 và C–E của M15, mỗi lượt 600 tin đo trong 60 s, thêm 150 tin khởi động. Ở từng cặp, UUID giao nhau đủ 600/600. Giữ hai đợt riêng khi tính thống kê. Không đưa M13 vào A. Phân vị trực tiếp từ từng lượt, không lấy trung bình phân vị làm p95 gộp.

| Cặp | M1 / M2 theo ID rút gọn | p95 M1 → M2 (s) |
|---|---|---:|
| A | M12 03 / 04 | 13,364 → 5,382 |
| B | M12 06 / 05 | 11,183 → 6,802 |
| C | 01 / 02 | 8,167 → 2,118 |
| D | 04 / 03 | 8,581 → 1,381 |
| E | 05 / 06 | 7,714 → 1,948 |

**Sáu lượt dài** có hai nguồn, mỗi nguồn phát một nửa tải. Sau 15 s khởi động, đo 900 s rồi xả tối đa 300 s. Mỗi ô có n = 1. Dùng cả các lượt đạt chuẩn ngay lần đầu. Tổng 48.600/48.600 tin trong cửa sổ được đối soát đến Influx sau xả. Các UUID có thể lặp giữa môi trường cô lập, phải đếm theo lượt. Tính cả ba cặp ngắn mới có 52.200 tin chính thức và 53.912 tin gồm khởi động.

| Tải (tin/s) | M1 / M2 | Tin mỗi lượt | p95 M1 / M2 (s) | Ghi trong cửa sổ M1 / M2 (tin/s) | Tăng Outbox M1 / M2 (tin) |
|---:|---|---:|---:|---:|---:|
| 8 | 08 / 07 | 7.200 | 0,321 / 0,225 | 7,999 / 8,000 | 0 / 0 |
| 9 | 09 / 10 | 8.100 | 10,020 / 0,304 | 8,898 / 9,000 | 91 / 0 |
| 10 | 12 / 11 | 9.000 | 99,620 / 31,749 | 8,963 / 9,647 | 933 / 317 |

Ở 8 tin/s, chênh p95 nhỏ hơn biên đồng hồ mỗi lượt. Ở 10 tin/s, xác nhận hàng đợi ổn định sau khi ngừng phát mất 104,48 s với M1 và 35,23 s với M2. Thứ tự M2 trước ở 8 và 10, M1 trước ở 9. Không ước lượng độ tin cậy, không kết luận ngưỡng tối đa từ ba điểm tải.

### Định danh và loại trừ
Các lượt 04, 09, 10 và 11 dùng a2. Lần đầu 04 chưa phát, 09 mất controller, 10 và 11 dừng theo ngưỡng. Chỉ dùng bản đã xác minh. M16 chỉ đọc lại dữ liệu.

Việc xác nhận tag từ xa cập nhật phần đính chính ở M14. Các bảng và nhận xét checkpoint giữ bối cảnh thời điểm đó. Nguồn trực tiếp là [hồ sơ lượt](../M15/m15_live_runs.csv). Gói công khai chứa số đo tổng hợp, đủ dựng bảng và hình. Phân tích từng UUID cần quyền đọc kho riêng.

## Ma trận phản hồi

Mã ngắn 01–12 tra [ID, image, SHA và fixture](../M15/m15_evidence_index.csv). [Báo cáo M14](../M14/M14_AUDIT_REPORT.md) dùng ID cũ. Trạng thái trong [checkpoint](../M15/M15_EXPERIMENT_REPORT.md) có trước phiên trực tiếp. Dùng [bàn giao M15](../M15/M15_M16_HANDOVER.md) cho nhật ký kiểm tra và [chỉ mục hình](../chapter4/FIGURE_INDEX.md) cho chú thích.

| Mục | Trạng thái | Phát hiện, nguồn và giới hạn | Vị trí sửa |
|---|---|---|---|
| B01 Nguồn | PARTIAL | 39 lượt M14, 12 lượt tải mới. Commit ca13aa4 và 226 checksum kết quả cũ khớp. Thiếu một số cấu hình lịch sử. Xem results/provenance.tsv. | 4.1 Môi trường |
| B02 Lọc và bao gói | PARTIAL | M11 Clean 1–3, 360/360 mỗi lượt, giảm trung vị 17,78% IPv4 dù không lọc. Mixed 270/360 và Noisy 180/360 hợp lệ, 3 và 2 cặp chính. Xem M14 B02. Chưa cô lập riêng tác động của lọc. | 4.2 Lưu lượng |
| B03 Lịch gửi | PARTIAL | M12 03–06, 2 cặp, 8,575 so với 9,233 xác nhận/s. M1 tính thời gian chờ sau thao tác, M2 tính từ khởi đầu. Thiếu cùng mốc sát publish ở M1. Xem m14_runs.csv. | 3 Cài đặt và 4 Nút thắt |
| B04 Đối chiếu tin | DONE | m14_pairs.csv có 20 giao tập, 18 theo cùng thiết kế sau loại Noisy 3 và M13 so M12 A. Sweep-12 chỉ chung 495. Chỉ so độ trễ trên giao tập phù hợp. | 4 Phương pháp |
| B05 Mẫu số mạng | PARTIAL | M11 sweep-two, 1.800 UUID offer, M0/M1 1.566.131/1.115.011 byte. Biên công việc lịch sử ước lượng theo UTC, xem M14 B05. | 4 Chi phí |
| B06 CPU | PARTIAL | M14 theo PID Pi có 36/39 cửa sổ bao trùm. 12 lượt mới dùng khoảng lấy mẫu thực. Thiếu tổng CPU toàn thiết bị cho riêng công việc. | 4 Tài nguyên |
| B07 RAM | DONE | M14 39 lượt, m15_resources.csv 12 lượt. Pi Python offer ở 10 tin/s dài 12/11 có RSS 35.452/35.620 KiB. Tách RSS và cgroup. | 4 Tài nguyên |
| B08 Đồng hồ | DONE | M14 39 lượt và 01–12 mỗi lượt sáu mẫu. Biên liên máy mới khoảng 117–121 ms, không hiệu chỉnh từng tin. Xem crosshost_bound_ms. | 4 Độ trễ |
| B09 Kết cục cũ | PARTIAL | [2.153 dòng](history_counts.csv), 1.948 đã lưu, 31 vượt hạn mức, 102 chưa rõ ở 35-a1, 72 phục hồi thủ công ở 05-a1 M12. Không tính 72 là tự phục hồi. | 4 Sự cố, 5 Giới hạn |
| B10 Độ bền | PARTIAL | M12 07/08 và B16. Biên PUBACK khác commit. Một lần dừng có lưu trạng thái chưa đủ cho crash hoặc mất điện. Xem M14 B10. | 3 MQTT, 4 Phục hồi |
| B11 Đồng nhất vỏ | NOT VERIFIED | Bỏ qua theo phạm vi, 0 cặp cùng vỏ mới. Không quy toàn bộ lợi ích cho lọc. | 4 Nhiễu |
| B12 Lặp ngắn | DONE | A–E, 5 cặp, 3 mới. Bảng trên và m15_live_pairs.csv. Số tin trong cặp không phải số lần lặp. | 4 Độ trễ |
| B13 Tải dài | DONE | 07–12, 6/6 lượt, 1 lượt/ô, 48.600 tin offer. 10 tin/s tăng tồn ở cả hai. | 4 Công suất |
| B14 Đo đồng thời | DONE | 12 lượt, 396 mốc Outbox, 144 dòng tài nguyên, 0 gói rơi ở capture. Xem các CSV M15. 03 có cảnh báo ICMP. | 4 Hàng đợi và chi phí |
| B15 Restart Consumer | NOT VERIFIED | Bỏ qua theo phạm vi, 0 lần. Tạm dừng Consumer trong B16 không tạo lần khởi động lại. | 5 Giới hạn |
| B16 Broker | DONE | [13-m2-window](broker.csv), 1/1 lần, 1 tin. Consumer đóng băng, Gateway nhận PUBACK và đã cleanup, snapshot Inbox 0. Dừng sạch Broker riêng sau xác minh. UUID có trong DB Broker, sau khởi động có 1 nhận mới và 1 trùng, 1 Inbox delivered và 1 HTTP thành công. Chỉ kết luận cho tình huống này. [M12 07/08](../M15/m15_recovery.csv) có 4/12 hàng đang chờ lúc yêu cầu, 350/350 lưu mỗi lượt, không cộng vào B16. | 4 Phục hồi |
| B17 Phiên thật | DONE | [Một ESP32-C3](node.csv), 291 tin trước ngắt trong 2.900,37 s. Tổng phiên 321/321 UUID từ UART đến Influx, một boot đầu phiên. Có tải cô lập chạy đồng thời. | 4 Phần cứng |
| B18 Nối lại | DONE | Cùng phiên, một lần ngắt riêng Node, 30 tin sau. Wi-Fi và MQTT trở lại, tin tiếp theo sau 6,70 s, khoảng cách 13,061 s. Không biết có mẫu nào chưa sinh. | 4 Phần cứng |
| B19 Kiểm chứng | DONE | validate.py kiểm 935 tệp riêng, 11 tệp M15 gốc, 12 bộ đo và hai bộ đối soát. 04-a1 chưa phát, 09-a1 ngắt controller, 10-a1 và 11-a1 chạm ngưỡng RAM. M14 giữ 11 lần hủy M11. | Phụ lục |
| B20 Hình | DONE | Ba hình bổ sung. Giữ hình cũ với phạm vi ban đầu. Xem FIGURE_INDEX.md. | 4 Kết quả |
| B21 Công bố | DONE | Gói công khai, manifest và mã dựng hình ở thư mục này. Đối chiếu SHA tại [lịch sử](https://github.com/ng-gbao/DATN/commits/main/) và [CI](https://github.com/ng-gbao/DATN/actions). | Phụ lục tái lập |
| B22 Bàn giao | DONE | Ma trận này và chỉ mục nguồn. Đối chiếu từng mục với báo cáo và ID đo. Không đánh giá duyệt nội dung Google Docs. | 4, 5 và phụ lục |

## Đối chiếu nguồn và phạm vi công bố

- B01–B10 căn cứ ma trận M14 và phần đính chính cuối báo cáo. B11–B18 căn cứ checkpoint và lần tiếp tục trực tiếp. B19–B22 là tiêu chí chốt kỹ thuật của M16. B19–B22 là nhãn bàn giao của đề bài, cần duyệt với người hướng dẫn nếu có thêm yêu cầu ngoài ma trận này.
- Các tên ngắn 01–12 dùng label trong m15_evidence_index, còn firmware Node là 1.3.0. Broker 13 chỉ có một thiết bị và một tin. Trace khẳng định Gateway đã nhận xác nhận thành công, hàng đã xóa, Consumer bị đóng băng, Inbox rỗng trước khi gửi lệnh dừng. Dữ liệu Broker chứa UUID được đọc sau dừng sạch. Trạng thái đang chạy không có ảnh chụp queue trực tiếp. Mốc xác nhận lấy từ trace ứng dụng trên kết nối TLS. Bản chụp header không đọc được nội dung PUBACK. Broker sản xuất được giữ hoạt động.
- Từ UART lúc MQTT ngắt đến xác thực lại mất 5,03 s. 291 + 30 tin được quan sát từ 19:54:16 đến 20:47:40 UTC ngày 26/12. So trùng theo UUID thiết bị, trường có kiểu và timestamp nguồn. Có 321 PUBACK cục bộ, không bỏ sót UUID đã ghi nhận. Khoảng chờ 13,061 s bắc qua ngắt. Một lượt có tải ghép cặp với phần chạy thật, cần ghi rõ khi diễn giải. Không đo độ trễ từ cảm biến đến đích bằng đồng hồ Node.
- M16 dùng số gốc từ [bàn giao M15](../M15/M15_M16_HANDOVER.md), riêng đồ thị hàng đợi dùng logical_pending từ m15_queues.csv. Ở 10 tin/s, tốc độ theo giờ ghi của cả cửa sổ là 8,963 và 9,647 tin/s. Nếu giới hạn thêm theo lô phát trong cửa sổ thì còn 8,948 và 9,642 tin/s. Byte/tin trong đồ thị chi phí dùng số đã lưu của toàn phiên, có khởi động và xả. Xem ghi chú B14 và chỉ mục hình. Chênh lệch CPU Python Pi 17,58% và 17,83% một lõi ở 10 tin/s quá nhỏ để suy ra lợi thế tài nguyên chung.
- M16 kiểm checksum bản gốc trước khi rút gọn. Giữ 9/11 tệp của bộ báo cáo M15 trong manifest công khai, trong đó bàn giao đã ẩn địa chỉ quản trị. broker.csv bỏ UUID duy nhất, node.csv tóm tắt 320 khoảng. history_counts.csv chỉ giữ số đếm theo loại. Hàm kiểm riêng gọi finalize.py trong thư mục tạm để kiểm cả bản trước ẩn. Các trường khoảng cách ở node.csv dùng thời gian từ yêu cầu đến tin tiếp theo và khoảng từ tin đầu đến tin cuối trước ngắt.
- Mỗi chỉ số đưa lên hình được lấy trực tiếp từ nhóm đo tương ứng. Các nhà xuất bản sau có thể dùng lại hình bằng liên kết trong [chỉ mục](../chapter4/FIGURE_INDEX.md). Sửa các kết luận tuyệt đối về exactly-once, khả năng xả tức thời và mức tiết kiệm do lọc. Duy trì trạng thái đóng băng kỹ thuật trừ khi phát hiện lỗi đúng sai có bằng chứng.

## Tái lập và đối chiếu

Từ gốc kho có lịch sử Git đầy đủ, dùng Python 3.14, Matplotlib 3.11.2 và Times New Roman. Cài sẵn phông hợp lệ hoặc đặt TNR_FONT tới tệp Times New Roman. Không phân phối phông.

~~~sh
python3 -B docs/M16/validate.py
python3 -B docs/M16/plot.py
sha256sum --quiet -c docs/M16/SHA256SUMS
~~~

- Ngày 27/12/2026, git ls-remote origin refs/tags/results-2026-12-21 xác nhận đúng commit ca13aa4. M11–M13 giữ nguyên thư mục results và mốc results-2026-12-21. Xem [chỉ mục](../../results/README.md), tag và SHA trong validate.py. Trong bản clone nông phải có commit lịch sử để so diff.
- M14 dùng [runs](../M14/m14_runs.csv), [pairs](../M14/m14_pairs.csv), [attempts](../M14/m14_attempts.csv) và history_counts.csv. m14.py và recovery.py là bộ phân tích có đầu vào riêng. Chỉ chạy trong bản sao tạm có bố cục kho riêng như báo cáo M14 vì chúng xuất cả dòng và UUID.
- [workload.csv](workload.csv) ghi cấu hình đã chọn. rate tính theo từng thiết bị, warm và offer tính bằng giây, seed chung cho từng cặp. M1/M2 dùng cùng giới hạn 10 lần/s, Outbox 10.000 hàng, replay TTL 600 s, adaptive tắt. M2 bật attempt_start_pacing. Cùng Consumer image. Hai phiên bản Gateway được định danh bằng commit và cây gói trong source-provenance.json riêng.
- Từ evidence/<run>, measure.py dùng analyze.py và results.py để tính b14.json, handover.py dùng trace và b14.json xuất năm bảng. Mỗi lượt dài chỉ đổi trần thu trace lên 56 MiB và thời hạn giám sát trong harness riêng. Kết quả kiểm tra ngắn ban đầu của 07 được giữ lại. Qua 600 s, kiểm tập ID còn hạn và toàn bộ commit bền vững, không yêu cầu cache giữ ID hết hạn. Các lượt dài không đổi chính sách truyền.
- Bản riêng: trước khi chạy lại, giữ bản sao tệp gốc theo manifest. Chế độ riêng từ gốc kho: đặt DATN-evidence cạnh DATN như phiên gốc, chạy `python3 -B docs/M16/validate.py --private`. Đọc LIVE.sha256, clock, trace, proof và dựng lại CSV trong thư mục tạm. Cần script finalize.py gốc và m16-private ngoài Git. Để tính lại B14 từ raw, dùng bản sao giải nén riêng của evidence/01–12 và chạy `python3 -B docs/M16/measure.py <các-thư-mục-lượt>` trên bản sao. Không chạy script phát. Tổng hợp lịch sử dùng history_counts.csv, phiên thật dùng node.csv và Broker dùng broker.csv. Giữ UUID, payload, log từng tin, PCAP, thông tin truy cập, địa chỉ mạng và bản gốc manifest đầy đủ ở kho riêng.
- M15_LIVE.sha256 kiểm phần công khai của checkpoint. Bản gốc 11 tệp được đối chiếu trước khi ẩn định danh. Bản riêng LIVE.sha256 có 935 mục. SHA-256 của danh mục này là 38d9720961b722f588a691270d3a2496c74faac16a5823ce426c6785c9005556. Chỉ báo cáo trên mẫu thực, giữ các lần chưa hoàn tất trong nhật ký riêng.

**Khuyến nghị M16:** dùng đồ thị từng lượt và ghi rõ thời gian xả. M2 giảm p95 trong cả năm cặp ngắn. Khi cần tránh tích hàng, 9 tin/s là mức M2 đã quan sát trong 900 s. Không cam kết SLA hoặc exactly-once toàn hệ thống. Đóng băng triển khai tại mốc này.

### Bảng và mẫu số theo nguồn

| Nguồn | Đầu ra kiểm tra và sử dụng |
|---|---|
| M11 ledger, M12 trace, M13 và phiên lịch sử | m14.py → m14_runs, m14_pairs, m14_attempts. Lấy Counter theo disposition của m14_history riêng → history_counts. Áp dụng đính chính M14 trước khi chọn cặp. |
| 07–08 M12 | recovery.py → m15_recovery.csv, giữ riêng 350 tin/lượt. |
| 01–12, workload, publisher, clock, trace, Influx và SQLite | analyze.py → results.py → measure.py → handover.py → m15_live_runs và m15_latency. m15_live_pairs đối chiếu từng cặp. Đọc m15_evidence_index cho source và ID thực. Tên scenario trong raw kế thừa M12, phân nhóm theo ID, thời lượng và tải. |
| Pi, Ubuntu, pcap và commit/cleanup | m15_resources, m15_network và m15_queues. [Hình và bộ lọc](../chapter4/FIGURE_INDEX.md). CPU chi phí toàn phiên trong live_runs khác CPU chỉ tiến trình Python trong hình. Không cộng ACK với toàn bộ thời gian worker đã gồm chờ ACK. |
| 13, physical | Đối chiếu một UUID trước/sau, replay, log Node và truy vấn lưu đích riêng → broker.csv và node.csv. Không khởi động lại thiết bị khi dựng bảng. |

**Đối chiếu loại trừ.** Xem execution.json và phases.jsonl ở setup-only-04-a1, interrupted-09-a1, interrupted-10-a1, interrupted-11-a1 trong kho riêng. Giữ 07/08 ở 8 tin/s. M12 07/08 trong m15_recovery.csv dùng ID và thời điểm khác. Đóng băng kỹ thuật, chỉ mở lại khi phát hiện lỗi ảnh hưởng tính đúng đắn.

Bản công khai dùng `sha256sum -c docs/M16/SHA256SUMS` kiểm các tệp bàn giao. Chạy trên máy có lịch sử Git đầy đủ. SHA của toàn bộ tệp CSV, script và hình nằm trong manifest. Việc dựng lại ảnh đúng từng byte cần cùng phông, Matplotlib và thư viện raster. Khi hệ thống kết xuất khác, đối chiếu số trên trục, nhãn và dữ liệu gốc qua validate.py.
