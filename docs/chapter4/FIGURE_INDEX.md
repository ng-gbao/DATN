# Chỉ mục hình định lượng Chương 4

Đối chiếu [Báo cáo DATN](https://docs.google.com/document/d/1Oa1rdEwCTYd_f9wzOYNoq0uD0s_gAp84ZvZqfIvWJ5c/edit) ngày 24/12/2026 với [results-2026-12-21](https://github.com/ng-gbao/DATN/tree/results-2026-12-21/results). Hình 4.1 là sơ đồ, 4.2 là ảnh phần cứng. Thông lượng, chẩn đoán G12 và đối chiếu M0/M1/M2 được trình bày trong bảng hoặc phần diễn giải. Dùng các tệp trong `figures/` khi dàn trang ở chiều rộng 14–15 cm. Các tệp M03 cũ ở thư mục cha chỉ mô tả VMware.

## Hình 4.3. Lưu lượng trên chặng Gateway – Server theo bộ dữ liệu

[PNG](figures/fig_4_3.png) · [SVG](figures/fig_4_3.svg) · [Cặp đo](../../results/m11/paired-comparison.csv) · [Ma trận](../../results/m11/experiment-matrix.csv) · [Định nghĩa](../../results/m11/metric-definitions.md)

Mỗi cặp cột biểu diễn tổng chiều dài gói IPv4 hai chiều tại Pi trong 180 s phát, sau 60 s khởi động, một thiết bị phát 2 bản tin/s. Chọn ip_offer_bytes, paired=True, historical-direct-ssh. Clean, Mixed, Noisy có tỷ lệ hợp lệ 100%, 75%, 50%. Lấy trung vị của 100 × (M0 − M1)/M0 theo từng cặp. Kết quả lần lượt 17,78%, 35,21%, 53,73%. Loại Noisy lần 3 do khác điều kiện quản trị. Không quy đổi sang thời gian chiếm sóng.

## Hình 4.4. Phân bố độ trễ theo mức tải đầu vào

[PNG](figures/fig_4_4.png) · [SVG](figures/fig_4_4.svg) · [Phân vị](../../results/m11/latency-results.csv) · [Số lượng](../../results/m11/throughput-results.csv)

M11 sweep, một thiết bị, 180 s phát, một lượt mỗi mô hình tại mỗi tải. Dùng controlled_publish_to_influx của các bản tin lưu được, từ lần thử phát đến phản hồi ghi InfluxDB thành công. Đổi ms sang s bằng cách chia 1 000. Đoạn thẳng nối p50 và p95 của cùng lượt. Hai ô tách historical-direct-ssh và direct-wifi-powersave-off. Không gộp sweep-two. Sai số đồng hồ liên máy hạn chế diễn giải chênh lệch nhỏ. Tại 12 bản tin/s có 1 184 và 900 mẫu, p95 là 73,92 và 0,22 s. Các tập UUID có thể khác nhau.

## Hình 4.5. Số bản tin chờ gửi trong thời gian gián đoạn và phục hồi

[PNG](figures/fig_4_5.png) · [SVG](figures/fig_4_5.svg) · [Mốc và đỉnh](../../results/m11/reliability-results.csv) · [Kịch bản](../../results/m11/experiment-matrix.csv)

Hai lượt outage-1-m0 và outage-1-m1, historical-direct-ssh, một thiết bị, 2 bản tin/s, 75% hợp lệ, 60 s khởi động và 180 s phát. Nguồn riêng trong DATN-evidence tại `Gateway/.local/reports/m11-finalization-20261217T180004Z/evidence/attempts/outage-1-m{0,1}/attempt-01/`. Đọc experiment.outbox.pending từ pi-samples.jsonl, đối chiếu TRANSFER.sha256. Dùng utc_ns của phases.jsonl cho outage_start, outage_end và drain_start. Mỗi lượt lấy lúc ngắt làm gốc riêng. Hiển thị từng mẫu có bộ đếm, không nội suy. M0 giữ bản tin thô, M1 giữ bản tin đã kiểm tra. Đỉnh 62 và 45, cuối lượt đều 0. Hàng đợi đã rỗng trước khi dừng phát. Mốc xác minh ổn định sau đó không phải thời điểm đầu tiên hàng đợi rỗng.

## Hình 4.6. Mức sử dụng tài nguyên của Gateway ở hai mô hình M1 và M2

[PNG](figures/fig_4_6.png) · [SVG](figures/fig_4_6.svg) · [Từng lượt](../../results/m12/results.json) · [Trung bình](../../results/m12/M12_target_means.csv) · [Báo cáo](../../results/m12/M12_REPORT.md)

M12 target A và B, các lượt hoàn tất 03–06, hai thiết bị tổng 10 bản tin/s trong 60 s sau 15 s khởi động. Trung bình số học hai lượt mỗi mô hình. Dùng cpu_seconds.pi (CPU người dùng và hệ thống trong cửa sổ phát) và pi_cgroup_peak_bytes chia 1 048 576 (đỉnh bộ nhớ cgroup từng lượt). CPU 8,97 và 9,67 s, bộ nhớ 26,03 và 27,19 MiB. Thời gian CPU trong cửa sổ cố định không cho biết chi phí trên mỗi bản tin.

## Giới hạn và tái lập

M11 còn 102 UUID lịch sử chưa rõ kết quả chuyển giao dù phát lại thành công. M12 giữ trạng thái PARTIAL ban đầu và ngoại lệ được phê duyệt, kể cả hai lượt hủy và 31 bản tin bị từ chối do hạn mức. M13 so sánh mô tả một lượt M0 với hai lượt mỗi mô hình M1 và M2. Không suy diễn ý nghĩa thống kê.

Chạy `python3 docs/chapter4/plot.py` với Matplotlib 3.11.2, Times New Roman (có thể đặt TNR_FONT tới tệp TTF) và DATN_EVIDENCE trỏ tới kho riêng cùng cấp DATN. Nếu thiếu thẻ cục bộ, script dùng đúng commit ca13aa4c5d845de1ce73e26046217b27594d9c73. SVG chứa đường nét chữ, PNG 300 dpi. Không cần chạy lại thử nghiệm.

## Bổ sung M16 sau Hình 4.9

Giữ 4.3–4.9 cho tập lịch sử. Hình 4.7 và 4.8 chỉ dùng A–B. Ba hình dưới đây chờ đánh số. [Tái lập và giới hạn](../M16/README.md) · [Mã vẽ](../M16/plot.py) · [ID và nguồn](../M15/m15_evidence_index.csv).

### Độ trễ theo cặp và theo tải

[PNG](figures/latency_pairs_rates.png) · [SVG](figures/latency_pairs_rates.svg)

**Chú thích đề xuất.** Phân vị 95 của thời gian từ phát tin đến ghi thành công vào InfluxDB. Bên trái ghép theo cùng tải 600 tin trong 60 s. Bên phải dùng thang log, một lượt 900 s cho mỗi mô hình và tải, gồm 7.200, 8.100 hoặc 9.000 tin.

[m14_pairs.csv](../M14/m14_pairs.csv) dùng a_ms/b_ms phần tử thứ hai tại M12 03/04 và 05/06, đảo thứ tự ở B. C–E dùng [m15_live_pairs.csv](../M15/m15_live_pairs.csv) tại 01/02, 03/04 và 05/06. Nét đứng nối hai số cùng cặp. Vạch chấm chia đợt. Bảng dài dùng end_to_end_p95_ms chia 1.000 từ [live_runs](../M15/m15_live_runs.csv). Tại 8, 9 và 10 tin/s, ID M1/M2 là 08/07, 09/10 và 12/11. Dùng cùng sáu ID cho hai hình tiếp theo. Thận trọng với chênh lệch nhỏ hơn biên đồng hồ. Không dựng khoảng tin cậy cho một lượt.

### Diễn biến hàng đợi trong 15 phút

[PNG](figures/outbox_long.png) · [SVG](figures/outbox_long.svg)

**Chú thích đề xuất.** Số tin Gateway đã commit và chưa cleanup mỗi 15 s trong cửa sổ phát. Ở 9 tin/s tồn M1 tăng 91 tin, M2 tăng 0. Ở 10 tin/s M1 tăng 933 tin và M2 tăng 317 tin.

[queues](../M15/m15_queues.csv), second và logical_pending, 61 điểm mỗi đường gồm hai biên. Từng ô dùng thang tung riêng để thấy dao động ở tải thấp. Nét nối chỉ hướng diễn biến giữa hai mốc. Không đo đỉnh nội khoảng bằng đường này. Xem drain_s trong live_runs để biết thời gian xả.

### Thông lượng và chi phí hoàn thành

[PNG](figures/work_cost_resources.png) · [SVG](figures/work_cost_resources.svg)

**Chú thích đề xuất.** Tốc độ ghi trong 900 s, lưu lượng IPv4 toàn phiên trên mỗi tin đã lưu và tài nguyên tiến trình Python Gateway trong cửa sổ phát.

Dùng delivered_s, ipv4_total_bytes từ live_runs và all_including_warm từ chỉ mục. Chia byte IP hai chiều toàn phiên, gồm khởi động và xả, cho 7.320, 8.236 hoặc 9.150 tin đã lưu. [Mạng](../M15/m15_network.csv) chỉ tính liên kết thí nghiệm. [Tài nguyên](../M15/m15_resources.csv) lọc pi/python/offer. CPU là 100 × cpu_s/seconds trên đúng mẫu PID. RSS là rss_peak_kib/1024. Khoảng PID có thể ngắn hơn 900 s. Không thay bằng cgroup hoặc cộng các tiến trình. Mỗi cột chỉ có một quan sát. Giữ B16 và B17–B18 dạng bảng vì mỗi phép chỉ có một sự kiện.
