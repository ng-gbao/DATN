# M15-Lite → M16 · Kết quả thực nghiệm ngày 27/12/2026

**B12–B14, B16, B17 và B18 đã hoàn thành trong phạm vi được duyệt.** Ở 9 tin/s, M2 duy trì hàng đợi ổn định hơn M1 trong lần đo 900 s. Ở 10 tin/s, cả hai tích hàng chờ dù cuối cùng ghi đủ dữ liệu. M16 cần phân biệt công suất trong cửa sổ phát với tỷ lệ lưu thành công sau khi xả hàng đợi.

## B12–B14 · Cách đọc số liệu

Có **5 cặp ngắn** gồm hai cặp A, B đã được chấp nhận từ [báo cáo trước](M15_EXPERIMENT_REPORT.md#kết-quả-tái-sử-dụng) và ba cặp C, D, E mới. Giữ nguyên p95 lịch sử M1/M2 ở A là 13,364/5,382 s và B là 11,183/6,802 s. Không chạy lại hoặc tính gộp các phân vị. Ba cặp mới lần lượt dùng thứ tự M1–M2, M2–M1, M1–M2. Tất cả dùng hai thiết bị mô phỏng, cùng seed, khởi động 15 s, sau đó 60 s ở 10 tin/s tổng cộng. Mỗi cặp dùng cùng thứ tự UUID và nội dung sau khi loại timestamp. UUID được tái sử dụng giữa các lượt trong kho tách biệt, nên khoá ghép liên lượt là (run, UUID).

**B13 có đúng một lần đo cho mỗi ô mô hình và tốc độ.** Hai thiết bị chia đều tải 8, 9, 10 tin/s. Lượt đủ điều kiện chính là lượt đo. Không lấy 900 s làm 15 lần lặp 60 s. Các dòng 01–06 là B12, 07–12 là B13. Có 52.200 lượt phát chính thức mới, gồm 3.600 ngắn và 48.600 dài, tất cả đối soát thành công tới Influx sau xả. Tính cả khởi động có 53.912 lần phát trong 12 lượt hợp lệ. Không cộng lượt gián đoạn, thử lỗi, quan sát sản xuất hoặc dữ liệu lịch sử vào mẫu này.

| Lượt | UUID offer | Ghi/s trong cửa sổ | p95 phát → Influx (s) | Outbox đầu → cuối | Cleanup cuối (s) | Settled (s) |
|---|---:|---:|---:|---:|---:|---:|
| 01-m1-10 | 600 | 8.917 | 8.167 | 13 → 77 | 8.16 | 12.57 |
| 02-m2-10 | 600 | 9.717 | 2.118 | 1 → 20 | 1.96 | 12.14 |
| 03-m2-10 | 600 | 9.800 | 1.381 | 1 → 12 | 1.18 | 11.27 |
| 04-m1-10 | 600 | 8.900 | 8.581 | 15 → 81 | 8.56 | 11.39 |
| 05-m1-10 | 600 | 9.033 | 7.714 | 12 → 71 | 7.71 | 11.47 |
| 06-m2-10 | 600 | 9.767 | 1.948 | 3 → 18 | 1.76 | 13.27 |
| 07-m2-8 | 7200 | 8.000 | 0.225 | 0 → 0 | -0.11 | 12.23 |
| 08-m1-8 | 7200 | 7.999 | 0.321 | 0 → 0 | -0.11 | 12.19 |
| 09-m1-9 | 8100 | 8.898 | 10.020 | 0 → 91 | 9.99 | 13.33 |
| 10-m2-9 | 8100 | 9.000 | 0.304 | 0 → 0 | -0.09 | 11.87 |
| 11-m2-10 | 9000 | 9.647 | 31.749 | 3 → 320 | 32.36 | 35.23 |
| 12-m1-10 | 9000 | 8.963 | 99.620 | 12 → 945 | 103.06 | 104.48 |

Ghi/s đếm UUID hợp lệ ghi thành công trong cửa sổ, có thể gồm phần khởi động đi qua ranh giới. Cột in_window_cohort_writes_s chỉ đếm UUID của chính lô offer ghi trong cửa sổ. p95 theo từng UUID từ lần phát có kiểm soát đến HTTP thành công, kể cả đuôi xả. Outbox logic là tập đã commit, chưa cleanup, lấy mốc mỗi 15 s theo đồng hồ monotonic của Pi. Cleanup cuối tính từ cuối lịch offer. Settled tính từ pha bắt đầu xả của controller, bao gồm thời gian xác nhận ổn định. Số liệu hàng chờ lấy mẫu có thể khác mốc logic vài tin.

Ở 8 tin/s cả hai kết thúc cửa sổ với Outbox rỗng. Mức chênh p95 khoảng 96 ms nhỏ hơn biên sai số liên máy của mỗi lượt. Ở 9 tin/s M1 tăng 91 hàng, M2 tăng 0. Ở 10 tin/s M1 tăng 933 hàng, M2 tăng 317. Tốc độ khi có hàng chờ trong hai lượt 10 tin/s khoảng 8,96 và 9,65 tin/s. Đặt 10 tin/s làm giới hạn không đảm bảo đủ công suất ổn định ở mức đó. Thứ tự chạy, môi trường Wi-Fi và một lần đo mỗi ô hạn chế suy rộng. Chỉ dùng 9 tin/s làm mức M2 đã quan sát trong phiên này.

### B14 · Dữ liệu dùng cho bảng và đồ thị M16

- [Từng lượt](m15_live_runs.csv) và [đối chiếu theo cặp](m15_live_pairs.csv) ghi rõ cửa sổ, tốc độ, phân vị, độ dốc, đỉnh, xả và sai số. Biên đồng hồ liên máy của 12 lượt xấp xỉ 117–121 ms. Không diễn giải chênh lệch cỡ này như hiệu ứng chắc chắn.
- [Độ trễ theo công đoạn](m15_latency.csv) ghi n, p50, p95, p99, max theo ms. Không cộng các p95. M1 và M2 khác mốc trace lúc bắt đầu gửi. Dùng p95 đầu cuối để so sánh chính.
- [Hàng đợi](m15_queues.csv) và [tài nguyên](m15_resources.csv) tách cửa sổ offer và toàn phiên theo PID. CPU là giây CPU hoặc phần trăm một lõi. RSS tính KiB, đỉnh cgroup tính byte và có thể gồm trang nhớ dùng cho trace. Không cộng đỉnh lặp lại của cùng cgroup. Số đo tiến trình bao gồm chi phí quan sát trong phạm vi đo.
- [Mạng](m15_network.csv) phân biệt hai chiều, theo pha và tổng. Đo IPv4/TCP trên tuyến Pi–Broker cô lập, gồm tải lại theo số thứ tự. Không cộng hàng all với các pha. Không suy ra dung lượng vô tuyến hoặc điện năng từ byte IP. Không mất gói tại bộ capture trong 12 lượt.
- [Chỉ mục bằng chứng](m15_evidence_index.csv) có ID thực, revision, image và SHA-256 của fixture. Trong kho riêng, b14.json giữ thêm chỉ số thời gian worker, chu kỳ khi có tồn, bộ nhớ và hàng đợi. Đường dẫn của từng lượt là evidence/<run>.

## B16 · Một lần khởi động lại Broker cô lập

Một bản tin hợp lệ qua M2. Sau khi Consumer đã kết nối, đóng băng riêng Consumer trước khi phát. Gateway ghi nhận PUBACK phía uplink và cleanup cùng UUID. Kiểm tra Outbox bằng SQLite thấy rỗng, Consumer vẫn đóng băng và ảnh chụp Inbox có 0 hàng. Chỉ khi bốn điều kiện này khớp mới dừng Broker riêng theo trình tự bình thường. Bản lưu Mosquitto khi đã dừng chứa UUID đúng một lần. Khởi động Broker rồi cho Consumer tiếp tục. Trình tự được xác nhận bằng trạng thái đóng băng, snapshot và trace, tránh dựa vào phép trừ thời gian giữa hai máy.

[Đối soát B16](../M16/broker.csv) ghi **1 ACCEPTED, 1 SINK_DUPLICATE, 1 hàng Inbox đã giao và 1 lần HTTP thành công**, Gateway thử lại 0 lần. UUID và digest của cả hai commit khớp cùng lần phát. Đây là một lần phát lại ở tầng vận chuyển. PUBACK chưa chứng minh Inbox đã commit. Kết quả giới hạn trong một lần stop/start có lưu trạng thái, Consumer tạm dừng có chủ đích và kết nối bền. Chưa kiểm tra mất điện, crash đột ngột, mất ổ đĩa hay xác suất mất dữ liệu. Không khởi động lại Consumer. Không gộp hai phiên backlog lịch sử vào phép thử này.

## B17–B18 · Một phiên ESP32-C3, firmware 1.3.0

Mở serial ghi nhận một lần boot ở đầu phiên. Từ 19:54:16 đến 20:47:40 UTC ngày 26/12, 321 UUID theo thứ tự UART khớp quan sát MQTT QoS 1, có 321 PUBACK và 321 UUID khớp đến Gateway, Consumer, Inbox delivered và trường có kiểu trong Influx. Không thấy boot thứ hai. Đầu phiên đọc uptime trước khi mở serial thuộc lần khởi động trước. Tính thời gian liên tục theo tin đầu và cuối, không cộng uptime cũ.

Trước khi ngắt, 291 tin trải trên 2.900,37 giây, khoảng cách trung vị 10,036 s và lớn nhất 11,038 s. Phần quan sát này đồng thời với tải cô lập. Sau khi kết thúc tải và B16, ngắt một lần liên kết của đúng Node thử nghiệm trên AP. UART ghi Wi-Fi ngắt rồi kết nối, MQTT xác thực lại sau khoảng 5,7 s từ yêu cầu. Tin tiếp theo tới bộ quan sát sau 6,70 s, cách tin trước 13,061 s. Có 30 tin sau yêu cầu và không thấy UUID bị lặp. [Các khoảng cách](../M16/node.csv) dùng đồng hồ monotonic tại Pi. Thời điểm yêu cầu từ VM và thời điểm nhận trên Pi có sai số liên máy. Không suy ra số mẫu lẽ ra đã sinh khi mất kết nối, thời gian hoạt động dài ngày hoặc hành vi của quần thể thiết bị.

## Nhật ký và giới hạn kiểm chứng

- SSH Wi-Fi tới IP Wi-Fi của Pi, khoá triển khai sẵn có. Địa chỉ cũ trong script M10 là bí danh khoá host. Harness riêng dùng .99. Không thay đổi quy tắc tường lửa, cấu trúc mạng, USB Gadget, firmware hoặc cấu hình sản xuất. Bốn container sản xuất đã được khởi động từ trạng thái dừng. Khi chốt, cả bốn healthy, Gateway ready, không còn hàng chờ sản xuất. B11 và B15 được bỏ qua.
- 04-a1 dừng ở bước cấp subnet Docker, chưa phát. 09-a1 mất controller. 10-a1 và 11-a1 bị ngưỡng bộ nhớ trống trên Pi chặn. Bảo toàn hai lần a2 cho 09 và 10 cùng lần a2 của 11, mỗi ô chỉ tính một lượt hợp lệ. Có 16 lần khởi tạo tải ghép cặp, 15 lần bắt đầu phát, 12 lượt hợp lệ. Có một cảnh báo ICMP ở 03, một lần truy vấn trạng thái sản xuất quá hạn sau thu thập 09. Khi tiếp tục, dịch vụ đã sẵn sàng và pending bằng 0. Không hạ ngưỡng an toàn.
- Các lượt 900 s dùng hook chẩn đoán trong môi trường cô lập để tăng trần trace 16 lên 56 MiB, ngưỡng dừng 52.000.000 byte và thời gian thu phù hợp. Không đổi logic M1/M2 hoặc Consumer. Mức tải 9 tin/s có 136 bản tin khởi động do làm tròn theo thiết bị. Giữ nguyên kết quả kiểm tra ban đầu của 07. Bộ kiểm tra ngắn yêu cầu giữ toàn bộ UUID suốt phiên, trong khi TTL là 600 s. Bản kiểm tra dài yêu cầu mọi UUID trong TTL và đối soát toàn bộ UUID qua dữ liệu bền vững. 07 còn 4.801 ID, 2.519 ID đã hết hạn, không thiếu ID còn hạn. Không phát lại 07.
- Số đo mới nằm trong thư mục riêng ../DATN-evidence/M15-Lite/live99 từ gốc kho. Tệp continuation.log, evidence/production-watch-continuation.jsonl và các thư mục setup-only, interrupted lưu các lần dừng. Các bản nén .gz bảo toàn nội dung. Giữ bằng chứng có payload, PCAP và dữ liệu thiết bị trong kho riêng. Không công bố thông tin xác thực. Báo cáo trước giữ nguyên lịch sử B16 được chấp nhận. Không chạy lại kiểm toán cũ.
- Kiểm tra SHA-256 từ thư mục live99 với lệnh `sha256sum -c LIVE.sha256`. Dựng lại bảng từ gốc DATN bằng `python3 -B ../DATN-evidence/M15-Lite/live99/tools/handover.py` rồi `python3 -B ../DATN-evidence/M15-Lite/live99/tools/finalize.py`. Các lệnh này đọc bằng chứng đã thu, không phát tải. Kết quả xác minh nằm ở verification.json và independent-verification.json từng lượt, physical/verification.json và closeout.json.
