# Biểu đồ thực nghiệm Chương 4

[Hình M16 và nguồn](FIGURE_INDEX.md#bổ-sung-m16-sau-hình-49) · [Bàn giao cuối và cách dựng](../M16/README.md)

[Hình 4.3–4.6 và điều kiện đo](FIGURE_INDEX.md) · [Mã vẽ](plot.py) · [Ảnh dùng cho báo cáo](figures/)

Chạy từ thư mục gốc với Python 3, Matplotlib 3.11.2 và Times New Roman. Đặt `TNR_FONT` tới tệp TTF nếu cần. Đặt `DATN_EVIDENCE` tới kho DATN-evidence cùng cấp với DATN. Chạy `python3 docs/chapter4/plot.py`. Script đọc kết quả theo thẻ [results-2026-12-21](../../results/) và kiểm tra commit gốc. Hình 4.5 và 4.8 cần dữ liệu riêng. PNG 300 dpi, SVG chuyển chữ thành đường nét, rộng 14,7 cm. Hai ảnh M03 ngoài figures/ thuộc thử nghiệm VMware riêng.

## Hình 4.7. So sánh độ trễ tại các công đoạn xử lý giữa M1 và M2

[PNG](figures/fig_4_7.png) · [SVG](figures/fig_4_7.svg) · [Lượt đo](../../results/m12/results.json) · [Đối chiếu](../../results/m12/M12_target_means.csv) · [Báo cáo](../../results/m12/M12_REPORT.md)

Hai cặp target A (03 M1, 04 M2) và B (06 M1, 05 M2), đều đã xác minh. Hai thiết bị, tổng 10 bản tin/s trong 60 s sau 15 s khởi động. Mỗi lượt nhận và lưu đủ 600 bản tin pha offer. Cột là trung bình p95 của hai lượt, chấm là trung bình p50. Hai ô có đơn vị khác nhau. Bảng dưới dùng ms, dấu / tách p50 và p95.

| Công đoạn | M1 | M2 |
|---|---:|---:|
| Gateway nhận đến ingress_dequeue | 0,740 / 102,592 | 0,753 / 177,803 |
| Commit Outbox đến lần gửi đầu | 7 904,685 / 12 155,527 | 3 566,363 / 5 956,733 |
| Gửi tới khi nhận PUBACK đường lên | 4,639 / 36,617 | 5,136 / 95,700 |
| Phát có kiểm soát đến ghi InfluxDB thành công | 7 990,077 / 12 273,101 | 3 726,306 / 6 091,918 |

Nguồn trong metrics lần lượt là latency.queue, commit_to_send_all_offer, latency.uplink_puback và latency.controlled_publish_to_influx. PUBACK tính theo các lần chuyển tiếp bắt đầu trong cửa sổ phát và được xác nhận (M1 A/B 511/519, M2 A/B 557/551), có thể gồm bản tin khởi động. Ba chỉ số còn lại theo 600 bản tin offer mỗi lượt. Độ trễ đầu cuối ghép theo ID, có sai số đồng hồ liên máy. Không cộng phân vị. M2 giảm thời gian chờ Outbox và độ trễ đầu cuối nhưng p95 đầu vào và PUBACK tăng.

## Hình 4.8. So sánh quá trình tích lũy và giải phóng Outbox giữa M1 và M2

[PNG](figures/fig_4_8.png) · [SVG](figures/fig_4_8.svg) · [Tổng hợp M13](../../results/m13/M13_target_comparison.csv)

Chọn cặp A vì đây là cặp target hoàn tất đầu tiên theo thứ tự chạy. Kho riêng tương đối với DATN_EVIDENCE là `Gateway/.local/reports/m12-resume-20261221/`. Tại `evidence/{03-m1-target-a,04-m2-target-a}/`, đọc publisher.jsonl, pi-samples.jsonl và phases.jsonl sau khi kiểm SHA256SUMS. Với từng mẫu có experiment.outbox.pending, lấy (monotonic_ns − scheduled_monotonic_ns)/10⁹ − 15. Đường nối các chấm chỉ dẫn mắt. Không chèn mẫu tại 0 hay 60 s. Dừng theo lịch tại 60 s. Tồn đầu kỳ do pha khởi động. Bảng ghi mẫu đầu và cuối trong cửa sổ, đỉnh toàn lượt và thời điểm mẫu 0 đầu tiên sau 60 s.

| Lượt | Đầu | Cuối | Đỉnh | Mẫu rỗng (s) | drain_s (s) |
|---|---:|---:|---:|---:|---:|
| 03 M1 A | 26 | 112 | 113 | 75,992 | 17,683938 |
| 04 M2 A | 9 | 51 | 51 | 66,312 | 11,497985 |
| 06 M1 B | 20 | 101 | 101 | 72,054 | 14,618939 |
| 05 M2 B | 14 | 61 | 63 | 67,528 | 11,716908 |

A có 67 và 69 mẫu từ đầu pha phát. M1 chuyển từ 5 sang 0 trong (73,916; 75,992] s, M2 từ 9 sang 0 trong (65,261; 66,312] s. Không biết chính xác thời điểm chuyển giữa hai mẫu. Theo tools/runner.py và tools/results.py, drain_s đo từ drain_start tới drain_settled, yêu cầu ít nhất 10 s, Gateway và Server hết tồn và MQTT sẵn sàng. Mức giảm 100 × (1 − 11,6074462765 / 16,151438139) = 28,13% áp dụng cho trung bình hai cặp. Không gán tỷ lệ này cho hai mốc rỗng trên hình. Hàng đợi vẫn tăng trong pha phát ở cả hai mô hình.

## Hình 4.9. Kết quả phân loại và loại bỏ bản tin tại Gateway

[PNG](figures/fig_4_9.png) · [SVG](figures/fig_4_9.svg) · [Quyết định](../../results/m11/throughput-results.csv) · [Đối soát](../../results/m11/data-quality-results.csv) · [Sổ lượt thử](../../results/m11/run-attempt-ledger.csv)

M11 composition, M1, một thiết bị, 2 bản tin/s trong 180 s. Bỏ 120 bản tin khởi động. Chọn các lượt COMPLETED, verified, selected thuộc historical-direct-ssh. Số đếm từng lượt giống nhau trong mỗi bộ. Noisy lần 3 đã xác minh nhưng khác điều kiện quản trị, chỉ dùng kiểm tra riêng. Trong kho riêng, ghép `Gateway/.local/reports/m11-finalization-20261217T180004Z/` với evidence_path trong CSV rồi đọc publisher.jsonl và gateway-trace.jsonl. Mỗi occurrence_id chỉ có một application_decision. Các cột tương ứng ACCEPTED, INVALID_JSON, SCHEMA_INVALID, DEVICE_ID_MISMATCH, REPLAY_DETECTED.

| Bộ | Lần lặp | Chấp nhận | JSON lỗi | Sai lược đồ | Sai ID thiết bị | Phát lại | Tổng/lượt |
|---|---|---:|---:|---:|---:|---:|---:|
| Clean | 1–3 | 360 | 0 | 0 | 0 | 0 | 360 |
| Mixed | 1–3 | 270 | 36 | 18 | 18 | 18 | 360 |
| Noisy | 1–2 | 180 | 72 | 36 | 36 | 36 | 360 |

Tổng 2 880 lượt phát, 2 250 chấp nhận, 630 loại bỏ. Không ghi nhận từ chối do hạn mức. Không suy rộng sang tải cao hoặc trộn với M08. M11 vẫn còn 102 UUID lịch sử chưa rõ kết quả chuyển giao. M12 đóng theo ngoại lệ, loại các lần hủy và giữ ghi nhận 31 lần từ chối hạn mức ở lượt lỗi. M13 có một lượt M0 và hai lượt mỗi mô hình M1/M2. Các so sánh mang tính mô tả.
