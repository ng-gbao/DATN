# M14 · Kiểm toán ngoại tuyến theo góp ý 25/12/2026

## Phạm vi và nguồn

Tại đầu phiên main theo origin/main, HEAD c7c5babe6a7bd4f33df7e7f718abce7282205515, hai hình fig_4_5_outage_recovery PNG/SVG chưa theo dõi. Không có ref results-2026-12-21 tại máy. **BLOCKED** với đối chiếu tag và nội dung GitHub độc lập. Dùng results/README.md, SHA256SUMS, provenance.tsv và bản lưu cục bộ. Cần ref đã xác thực cùng manifest phát hành để kết luận hai bản đồng nhất. Không suy diễn ID lịch sử từ tên thư mục hay ngày trong bản đã ẩn danh. Dùng SHA trong results/m11/benchmark-config.json (aac682a9), results/m12/source-provenance.json và M12_REPORT.md (ce021a55), results/m13/THESIS_TECHNICAL_HANDOVER.md. Có sai khác chuỗi SHA giữa một số bản báo cáo và snapshot, giữ nguyên provenance từng bản.

Chạy từ gốc DATN bằng `python3 -B docs/M14/m14.py` với thư mục DATN-evidence cạnh repo. R là Gateway/.local/reports trong kho riêng. [Bảng run](m14_runs.csv) ghi đường dẫn tương đối R và execution ID từ trace. [Bảng cặp](m14_pairs.csv) theo thứ tự a,b, mỗi ô ms là [p50,p95]. [Bảng lịch sử](../M16/history_counts.csv) trỏ theo số dòng 1-based publisher.jsonl trong run, không xuất UUID hoặc payload. Các bảng là số liệu dẫn xuất.

- M11 dùng R/m11-finalization-20261217T180004Z, tools/analyze.py, charts.py, evidence/original và attempts. results/m11/{experiment-matrix,run-attempt-ledger,throughput-results,data-quality-results,traffic-results,resource-results,latency-results,paired-comparison}.csv xác định lựa chọn, cohort và chỉ tiêu. docs/chapter4/plot.py là đồ thị hạ nguồn. 48 mục chọn trên 61 lần theo báo cáo, ở đây đọc lại 32 run composition và sweep. Giữ nguyên ledger cho smoke, calibration, burst, outage, restart, repeat và các lần bị loại.
- R/g10-replay-20261220T161506Z và g12-bottleneck-diagnosis-20261220T163844Z đối chiếu results/g10 và g12. G12 low-load, target-load và reduced-pacing-cap là chẩn đoán M1, lần cuối hạ trần xuống 8/s. Báo cáo G12 ghi peak 121 → 222, không gộp với target.
- R/m12-resume-20261221/evidence dùng 01–06, xem riêng 07 outage, 08 restart, historical-aborted và pending-recovery. R/m13-finalization-20261221/evidence/01-m0-target chỉ một lượt. Dùng config.json, verification.json, tools/analyze.py, verify_run.py, compare-m13.py, results/m12/M12_target_means.csv và results/m13/M13_target_comparison.csv. M13 tổng hợp lại M12. Bản ZIP, các checkpoint M11 và M12 implementation/resume trùng dữ liệu không tăng n. Dạng thời gian, dấu vết và byte lấy từ bản riêng, tránh ghép bản đã thay định danh theo chuỗi gần giống.

## Ma trận B01–B10

| Mục | Trạng thái | Bằng chứng và giới hạn |
|---|---|---|
| B01 | PARTIAL | Bảng run, ledger, mã và provenance trên. Thiếu xác thực tag từ xa, cấu hình hiệu lực đầy đủ từng dịch vụ. |
| B02 | PARTIAL | clean/mixed/noisy 1–3, traffic-results và trace. B11 cần cùng đóng gói để cô lập nguyên nhân. |
| B03 | PARTIAL | G12, 01–06 M12, sweep-two. M1 thiếu mốc ngay trước publish. B13 đo dài, B14 đo trực tiếp. |
| B04 | VERIFIED | 20 đối chiếu UUID trong bảng cặp, gồm Noisy 3 chỉ để kiểm tra. Latency từng occurrence bị trùng MISSING, cần B11. |
| B05 | PARTIAL | capture_ip và capture_unique, sweep-two và target A/B. Biên thời gian đồng nhất sát lúc hết hàng MISSING. |
| B06 | PARTIAL | pi-samples, Pi Python 36/39 cửa sổ bao trùm. Tổng CPU toàn thiết bị cho công việc MISSING. |
| B07 | VERIFIED | PID RSS và memory.current được tách cho 39 run, cùng quy ước lấy mẫu. |
| B08 | VERIFIED | clock-*.txt, bound_ms, cặp composition 1–3. Chỉ áp dụng cho 39 run có đủ 6 mẫu. |
| B09 | PARTIAL | 35-a1, 05-a1 lịch sử và bảng lịch sử. Kết cục gốc G10 BLOCKED nếu thiếu snapshot đúng thời điểm. |
| B10 | PARTIAL | M12 07/08, mã và cấu hình dưới đây. B15–16 cần kiểm tra gián đoạn sau PUBACK. |

## B02 và B05 · Lưu lượng

Pi wlan0, bộ lọc IPv4 TCP giữa hai đầu của luồng TLS thí nghiệm theo capture-command.txt từng run, cộng ip_bytes hai hướng gồm ACK TCP, retransmission, điều khiển và TLS. Không đo airtime. Offer là [scheduled start + warm, + offer_s), tính cả pha outage nằm trong cửa sổ. Dùng tổng up/down M11 và số verifier M12/13, kiểm lại từ ip-headers.csv khi có. capture_ip cộng toàn capture từ thiết lập đến kết thúc gồm idle, warm, offer và drain. capture_unique đếm UUID khác nhau trong influx.csv cả warm. Chi phí toàn phiên = capture_ip / capture_unique. Cần so cùng số bản tin và cùng lịch. Với M11 có run chỉ còn capture.txt và traffic-results đã tổng hợp, không thể phân lại mọi gói theo biên mới. Phần idle và thời gian xác nhận drain cũng phát sinh byte. Không nội suy ngược từ goodput.

M11 một thiết bị 2/s, warm 60 s, offer 180 s. Mỗi mô hình 360 occurrence offer. Trung vị theo cặp 100 × (1 − M1/M0), riêng từng cửa sổ, không gộp packet.

| Tải | Cặp | Stored mỗi mô hình / offer | Giảm offer IP | Giảm toàn capture | UUID cả phiên mỗi bên |
|---|---:|---:|---:|---:|---:|
| Clean | 3 | 360/360 | 17,78% | 18,10% | 480 |
| Mixed | 3 | 270/360 | 35,21% | 30,74% | 390 |
| Noisy | 2 | 180/360 | 53,73% | 43,59% | 300 |

Noisy 3 khác cohort quản trị. Giữ kết quả đơn lẻ. Clean 3 có 221.040 B nguồn mỗi bên, M0 gửi 336.960 B gồm 115.920 B vỏ, M1 gửi 262.080 B gồm chênh ròng 41.040 B sau chuẩn hóa. IPv4 428.186 → 352.070 B. Cả hai chuyển 360, không có đóng góp từ loại bản tin. MQTT, TLS, ACK, truyền lại và phân đoạn ảnh hưởng phần còn lại. Không thể định lượng riêng tác động lọc trên IP bằng phép trừ này.

Mixed 1 chuyển 360 → 270, 314.142 → 197.640 B. Noisy 1 chuyển 360 → 180, 292.110 → 128.340 B. Mixed loại 36 JSON, 18 schema, 18 sai thiết bị và 18 replay, Noisy gấp đôi. Xem decisions từng dòng. valid theo oracle đầu vào, accepted theo chính sách tại nơi xử lý, stored theo UUID có mặt ở đích. Tỷ lệ chia cho offer, hiệu suất sau duyệt chia cho accepted. offer_bytes và pub_bytes là tổng bytes của source_attempt trong offer và toàn phiên. forward_offer là lần thử gắn với occurrence nhận có raw_digest thuộc offer, kể cả thử lại ngoài cửa sổ. overhead_vs_raw_B lấy bytes lần thử trừ bytes gốc của cùng occurrence. Digest lặp xuyên pha có thể gây nhập nhằng, ưu tiên composition đã kiểm đủ 360. all_attempt_bytes đếm cả retry, confirmed đếm kết quả thành công. Không cộng lớp lồng nhau.

M11 sweep-two cùng 1.800 UUID offer, sau drain 2.400 gồm warm. M0/M1 lần lượt 1.566.131/1.115.011 B offer và 2.280.011/1.780.947 B toàn phiên. Sweep-12 chỉ chung 495, riêng 689/405, không so như cùng đầu ra. M12 target A M1/M2 376.126/412.741 B offer rồi 560.625/559.293 B toàn phiên, B 382.011/407.609 rồi 557.050/563.431 B, mỗi lượt 750 UUID. Hai cặp đổi chiều chênh lệch toàn phiên. M13 M0 513.414 rồi 729.147 B. M12 07 có lỗi verifier cũ cộng quá cutoff outage, xem M12_REPORT và verification đã sửa. Drain 16,15/11,61 s trung bình M1/M2 là thời gian đến xác nhận ổn định, kể cả chờ và polling. Thời điểm chính xác queue rỗng lần cuối cần log transition.

## B01, B03 · Đường xử lý và lịch gửi

Gateway/src/gateway/__main__.py run, raw_forward.py process, raw_envelope.py, raw_spool.py và Server/server/raw_consumer.py accept cho thấy M0 lưu từng occurrence kèm vỏ nhị phân ở Pi rồi Server quyết định. M1 dùng processing.py process và source_validation.py decide tại Pi. Bucket theo device, refill monotonic, 5 token/s, burst 10, lấy sau nhận diện thiết bị trước kiểm QoS, retain, parse sâu và kiểm replay. Gọi lúc xử lý nên spool làm thay đổi quyết định quota ở M0. Sweep-8 có 540 quota reject mỗi bên nhưng chỉ chung 825/900 UUID. Sweep-5 M0 loại 2, M1 0. Sweep-12 M0 loại 976, M1 1.260. Không gọi mọi reject là dữ liệu sai nội dung.

delivery.py, mqtt.py publish_stored/confirm và config.py cho thấy M0/M1 đặt next_send sau lúc thao tác trả về cộng 1/max_per_second. M2 bật attempt_start_pacing, đặt hạn tại callback ngay trước Paho publish. Chờ đồng bộ PUBACK, cleanup và công việc khác vẫn chiếm worker. Khi chưa rõ kết quả giữ info FIFO, có backoff lũy thừa chặn trên, không phải mỗi vòng thử đều publish mới. G12 chẩn đoán chu kỳ M1, xem thêm results/g12/M2_OPTIMIZATION_PROPOSAL.md. M2 là điều chỉnh triển khai.

Bảng run dùng monotonic Pi, hai đầu khoảng cùng nằm trong offer. M0/M1 dùng forward_attempt trước gọi, M2 dùng attempt_start_monotonic_ns ghi kèm publish_start. starts_s chia cho giây offer. attempt_confirm_ms là [p50,p95] từ forward_attempt đến uplink_result thành công, gồm chi phí gọi và chờ. Khoảng cách liên tiếp không phải thời gian ACK. all_attempts, confirmed, cleanup, server_ack và capture_unique khác mốc. Mixed 1 M0 có 481 lần thử, 480 xác nhận. Một thử lại có thể chỉ chờ kết quả cũ.

| M12 target | Số khoảng | p50 / p95 ms | Lần bắt đầu/s | p95 tới xác nhận ms |
|---|---:|---:|---:|---:|
| M1 A | 510 | 105,76 / 135,21 | 8,517 | 34,79 |
| M2 A | 556 | 100,88 / 120,00 | 9,283 | 116,74 |
| M1 B | 518 | 105,58 / 139,34 | 8,650 | 38,45 |
| M2 B | 550 | 100,88 / 105,85 | 9,183 | 74,66 |

M12 600 offer/60 s, 150 warm. Xác nhận trong offer trung bình 8,575 và 9,233/s, tăng pending 83,5 và 44,5 hàng theo M12_target_means. M2 vẫn tích hàng. M13 có một M0 8,833/s. Giới hạn cấu hình 10 lần/s chưa chứng minh tải bền vững. Không suy ra bão hòa phần cứng hay nhân quả từ hai lượt.

## B04 và B08 · Độ trễ

Giao UUID theo cặp lịch workload, trong từng run lấy application_id của source_attempt offer có message_id trong influx.csv và mốc influx_http_success HTTP 204 đầu tiên. Trừ utc_ns trực tiếp từ lúc thử phát ở Pi đến phản hồi ghi ở Ubuntu. Phân vị tuyến tính (n−1)p, ms. Đây là thời điểm quan sát ghi thành công. Mỗi run có latency đầy đủ trên các UUID truy nguồn duy nhất, bảng pairs tính lại trên giao, không cộng p95 công đoạn. UUID lặp ở Mixed/Noisy loại khỏi latency 18/36 vì thiếu ánh xạ occurrence duy nhất, vẫn giữ trong tổng stored. Sweep-5 có 898 chung, p95 M0 1.253,96 và M1 226,63 ms. Sweep-two 1.800 chung p95 20.311,81 và 42.205,36 ms. Đối chiếu M13 với M1 A là mô tả khác đợt cùng UUID, không độc lập thêm một lần lặp M1.

Sáu tệp Chrony/run Pi và Ubuntu trước, trong, sau đều Leap Normal. offset_abs_ms là độ lớn System time, không hiệu chỉnh lại UTC. bound_ms là max qua ba pha của tổng hai host (|System time| + Root dispersion + Root delay/2), đổi ms. So |Δp95| với tổng hai bound. Dùng controlled_publish_to_influx_p95_ms trong results/m11/paired-comparison.csv. Clean 3, Mixed 2–3, Noisy 1–2 đều trong biên ở từng cặp, tổng 7/8. Mixed 1 chênh −510,76 ms vượt 269,77 ms. Biên đồng hồ không đo biến động giữa các lượt và không phải khoảng tin cậy. Khoảng cùng máy dùng monotonic. Không bù offset lịch sử chưa đo.

## B06–07 · Tài nguyên

Đọc pi-samples.jsonl hoặc pi-monitor.jsonl, lấy đúng PID Python từ gateway-trace. Chênh user_ticks + system_ticks chia ticks_hz, từ mẫu đầu tới cuối PID, chia pid_window_s monotonic nhân 100 cho % một lõi. Khoảng lấy mẫu danh định 1 s cộng chi phí monitor. cpu_per_capture_unique chỉ tính khi mẫu bao trùm từ lần phát đầu tới HTTP success cuối, tính cả warm và thời gian rỗi trong cửa sổ PID. Thiếu biên tại sweep-two M0, 01 M13 và 06 M12. Clean 1 M0/M1 dùng 8,32/13,85 CPU-s trên 480 UUID, 0,01733/0,02885 s mỗi UUID. M12 A 14,30/14,82 trên 750. Không cộng lẫn với CPU toàn Pi hoặc Ubuntu.

RSS KiB tối đa PID và cg_max_B cực đại memory.current của service Pi trên mẫu cả run khác bộ nhớ toàn máy, memory.peak của kernel và RSS cộng dồn. M12 A RSS 34.272/34.204 KiB, cgroup 27.312.128/29.175.808 B. M13 tools/compare-m13.py lấy M0 từ pi_memory_peak nhưng dùng bảng M12 cho mô hình khác. Dùng lại cùng bộ lấy mẫu CSV để tránh lẫn scope, đặc biệt figure dùng RSS với cgroup. M13 CPU cộng PID được theo dõi trong offer, khác cửa sổ PID đầy đủ ở đây. Server có server-samples, PID broker, Python và influxd, xem resource-results và tools/analyze.py cpu_samples. coverage chỉ kiểm tra biên trên UTC quan sát được. Tích lũy toàn PID có thể chứa thời gian khởi tạo và chờ. Chưa có tổng CPU thiết bị theo đúng vòng đời xử lý. Không quy đổi tỷ lệ tổng hợp ra CPU-s.

## B09 · Lịch sử

- M11 ledger có 11 ABORTED, giữ mọi path, issue, selected và replacement theo run-attempt-ledger.csv. Smoke 01/02, Clean 08 a1/a2, Noisy 18,20,22, sweep 31 a1/a2 và 35 a1/a2. Hai restart 41/42 giữ FAILED VERIFICATION gốc cùng kết quả duyệt lại. [Bảng ngoại lệ](m14_attempts.csv) đếm các event còn đọc được, gồm warm. committed ở M0 là raw spool, ở M1 là Outbox. stored_snapshot là UUID trong bản xuất tại thời điểm thu, 0 ở bản xuất rỗng chưa chứng minh mất. 35-a2 có đủ 206 commit và 206 UUID trong sink. 43/44 a1 hoàn tất nhưng bị loại do dọn mạng Docker chồng cửa sổ calibration, thay cả cặp. 20-a1 gián đoạn khi Ubuntu tắt. G10 replay có preflight 7 bản ghi vật lý và kiểm tra production riêng 5/5. Hai tập không bù cho run bị ngắt. Không coi lần thay thế là bằng chứng cho lần trước. evidence/recovered/sweep-8-1-m1-attempt-01 và 02/reconciliation.json ghi 803 = 771 Inbox delivered + 32 pending và 742 = 728 + 14 định danh pending riêng (15 hàng), chưa đủ để gán tất cả đã ghi.
- m10-m11-180004-35-a1 bị ngắt bởi guard Wi-Fi. 1.492 valid nguồn có PUBACK và commit, 1.390 có Influx đối chiếu. 102 còn lại khớp chính xác replay-source.jsonl G10. m10-m11-g10-161506-01-a1 thay timestamp, 102 UUID có trong sink mới. Trạng thái gốc UNKNOWN. Cần Outbox, Inbox, broker state và truy vấn đích thuộc đúng phiên trước reset. Xem results/g10/G10_TARGETED_REPLAY_REPORT.md và g10-reconciliation.json tại attempt-01.
- R/m12-resume-20261221/evidence/historical-aborted, m10-m11-m12-180922-05-a1 có 661 valid gồm warm với PUBACK, 31 bị quota, 630 commit, 558 stored, 72 khớp tập forward_attempt của pending-recovery và original-timestamp-influx.csv. Bản sao lưu được phục hồi thủ công vào sink riêng. 06-a1 cùng epoch dừng trước phát. M12_REPORT giữ lỗi deadline health lịch sử và PARTIAL, 8 lượt chọn đạt 4.000/4.000 gồm warm, cộng 630 theo run thành 4.630. M12 07/08 outage và restart Gateway mỗi lượt 350, riêng 08 có 160 pending qua đổi PID. Không suy rộng sang restart Consumer hoặc Broker đang có dữ liệu trong RAM.

## B10 · Ranh giới bền vững

- Node/src/telemetry.cpp tạo ID theo thiết bị và MAC, MQTT 3.1.1 enqueue QoS 1 retain 0, không thấy đặt rõ Clean Session. Publisher thử nghiệm tools/scheduler.py dùng ID run theo thiết bị. experiments/m10/provision.py tạo local 18885 không ghi tùy chọn persistence, upstream TLS 8883 ánh xạ 18887 bật persistence tại /mosquitto/data/, autosave_interval 1, bind broker-data theo experiments/m10/compose.yaml. Cấu hình triển khai deploy/m04/templates/mosquitto.conf bật persistence /var/lib/datn-local-broker/, Server/mosquitto/mosquitto.conf dùng /mosquitto/data/ và autosave_interval 10 với volume mosquitto-data trong Server/compose.yaml. Chưa xác minh mọi override lịch sử, autosave local và phiên sau crash. Tài liệu đối chiếu ngoại tuyến theo [MQTT 3.1.1 §§3.1.2.4, 3.4, 4.1, 4.3.2](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html) và [Mosquitto persistence, autosave_interval](https://mosquitto.org/man/mosquitto-conf-5.html).
- Gateway mqtt.py tạo simugw-UUID, v311 Paho mặc định clean, subscribe và publish QoS 1. __main__.py enqueue vào RAM, ACK tự động của subscriber có thể trước worker commit. PUBACK cho Node xác nhận broker local nhận. Quá tải ingress hoặc chết trước SQLite có thể tạo khoảng trống.
- outbox.py accept ghi replay và hàng chờ trong giao dịch, raw_spool.py lưu occurrence M0. Gateway thấy PUBACK upstream rồi acknowledge xóa hàng, ghi cleanup. Nếu chết trước cleanup có thể gửi lại. Sau cleanup mà broker mất state trước khi Consumer commit, Gateway thiếu bằng chứng đích. Autosave định kỳ không chứng minh fsync từng PUBACK.
- Server/server/mqtt.py, consumer.py on_message, raw_consumer.py, storage.py Inbox. MQTT_CLIENT_ID ổn định theo run hoặc thesis-server-consumer, persistent=True, clean_session=False, manual_ack=True, QoS 1. Nhánh hợp lệ commit SQLite /state/inbox.sqlite3 trên consumer-state trước ACK subscriber. Nhánh từ chối cũng có thể ACK. M0 ledger occurrence, Inbox theo device/message, lỗi ghi giữ pending để retry hoặc quarantine tùy lỗi. Sau HTTP thành công delivered cập nhật cờ, còn hàng chống trùng. Crash giữa HTTP và commit có thể ghi lại. Chỉ chứng minh đối soát trong các kịch bản đã đo. Không có bảo đảm exactly-once hay bảo toàn tuyệt đối.

## Kiểm tra chéo và giới hạn tái lập

Lệnh tại gốc `python3 -B docs/M14/m14.py` chạy thành công. Đối chiếu số stored với throughput và data-quality M11 hoặc verification M12–13, p95 với latency-results hoặc cross_p95_ms, ghép attempt/result theo occurrence, kiểm đồng hồ và truy vấn đích sau khôi phục. Đọc bảng latency với n của từng run, p95 không gộp mẫu. Dùng starts_s cho số lần bắt đầu trong offer. Tệp pairs ghi các cặp liền kề theo ID trong mỗi block, đặc biệt B có M2 đứng trước. comparable chỉ kiểm cờ loại cohort Noisy 3. Luôn xét riêng epoch M13.

Đã kiểm SHA-256 226 mục theo results/SHA256SUMS, đối chiếu 39 run, 20 cặp gồm 19 cặp dùng mô tả, 2.153 dòng lịch sử và 15 ngoại lệ ledger. Kiểm 7/8 trực tiếp từ số tái tính. Biên CPU coverage dùng thời gian UTC quan sát và có thể chịu sai số hai máy. quality.valid gốc M11 là valid_offered, các lịch valid M12–13 kiểm bằng fixture và đối soát. Cột stored chỉ yêu cầu UUID hiện diện trong export, kiểm kiểu dùng verifier lịch sử. Chưa kiểm lại từng trường trên mọi điểm hoặc giải nén lại mọi ZIP.

## Bàn giao luận văn

Trích bảng runs theo run ID và pairs theo UUID. Clean giảm 17,78% IP hai chiều trung vị 3 cặp 360/360 trong 180 s do khác cách đóng gói và vận chuyển khi không có lọc. Mixed và Noisy lưu 75% và 50% trên tổng phát, 100% trên tập hợp lệ ở composition. Ở 10/s hai thiết bị 60 s, p95 E2E M1 → M2 trên 600 UUID chung mỗi cặp là 13,364 → 5,382 s và 11,183 → 6,802 s. M0 một lần 9,097 s. Nêu đồng thời tồn đọng, sample size 1/2/2, hai epoch, fixture có kiểm soát, RSS riêng cgroup và ngoại lệ B09. Không suy ra hiệu quả dài hạn, ưu thế phổ quát hay nguyên nhân chỉ từ tỷ lệ byte.

## Đính chính khi duyệt M15-Lite

Fetch results-2026-12-21 thất bại do DNS GitHub. Commit dự kiến ca13aa4c5d845de1ce73e26046217b27594d9c73 có sẵn. Git diff commit này với results/ rỗng, gồm SHA256SUMS, tree 6a4e965a5114b9a6dc1c2609cae84dcd5c630f4b. Chưa xác thực ref từ xa. B01 vẫn PARTIAL.

B04 có 20 phép giao tập. Loại Noisy 3 và M13 so M12 A khỏi tổng cặp tương đương, còn 18 cặp nội bộ theo thiết kế. Cờ comparable trong bảng cũ chỉ xét Noisy 3. M13 khác epoch, chỉ mô tả dù cùng UUID. Bảng M15 bổ sung biên công việc cho bốn lượt target, giữ giới hạn đồng hồ và mọi ngoại lệ M14.
