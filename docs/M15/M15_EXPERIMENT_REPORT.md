# M15-Lite · Handover M16

> **Cập nhật sau khi khôi phục truy cập** · [Kết quả chính thức và bàn giao M16](M15_M16_HANDOVER.md). Các trạng thái BLOCKED và PARTIAL dưới đây ghi nhận checkpoint trước chiến dịch trực tiếp.

Ngày 27/12/2026, main c7c5babe6a7bd4f33df7e7f718abce7282205515. Preflight bị chặn trước phát. Socket TCP Pi và localhost trả EPERM, Docker socket permission denied, thiếu ttyUSB/ttyACM và serial by-id. Đĩa còn 3 GiB. Chưa xác minh health, đồng hồ hiện tại hoặc volume cô lập. Thời gian chiếm thiết bị 0 phút trên 180–240 phút. Không có lượt mới, không có dữ liệu fault hay UUID Node mới. Cần phiên trên VM có LAN tới Pi, quyền Docker, serial và Node thật.

## Ma trận liên kết với M14_AUDIT_REPORT.md

| Mục | Trạng thái | Đóng góp / giới hạn |
|---|---|---|
| B01 | PARTIAL | Commit và tree results khớp, ref GitHub chưa xác minh |
| B02 | PARTIAL | Clean 17,78%, chưa tách IP cùng vỏ |
| B03 | PARTIAL | M1 có forward_attempt, M2 có publish_start |
| B04 | VERIFIED | m14_pairs.csv, chỉ dùng cặp cùng cohort cho đối chiếu chính |
| B05 | PARTIAL | Bổ sung work_ip có biên UTC ước tính |
| B06 | PARTIAL | PID Pi, cửa sổ thiếu để trống |
| B07 | VERIFIED | RSS KiB và memory.current B riêng |
| B08 | VERIFIED | Chrony sáu mẫu mỗi run M14 |
| B09 | PARTIAL | 102 kết cục gốc chưa rõ, 72 phục hồi thủ công |
| B10 | PARTIAL | Thiếu thử broker sau PUBACK |
| B11 | PARTIAL | Bỏ qua theo điều kiện, raw_envelope.py và processing.py khác định dạng |
| B12 | PARTIAL | 2/5 mỗi mô hình, 0 mới, 3 cặp bổ sung BLOCKED |
| B13 | BLOCKED | 0/6 lượt 900 s, 8/9/10 mỗi mức một lượt mỗi mô hình |
| B14 | PARTIAL | Đo lại trên M12, thiếu trace dài |
| B15 | BLOCKED | 0 Consumer restart tùy chọn, chưa đánh giá nhu cầu sau B16 |
| B16 | PARTIAL | Hai lần Broker stop/start lịch sử có hàng chờ, thử riêng sau PUBACK bị chặn |
| B17 | BLOCKED | 0/1 phiên liên tục |
| B18 | BLOCKED | 0/1 ngắt nối Node |

## Kết quả tái sử dụng

Từ gốc chạy `python3 -B docs/M15/m15_lite.py`. Bảng dữ liệu (bản cũ lưu riêng, xem m15_lite.csv) và manifest tại ../DATN-evidence/M15-Lite/manifest.json. Raw giữ nguyên tại path trong m14_runs.csv dưới Gateway/.local/reports của kho riêng. Revision xem results/m12/source-provenance.json. Dùng config, runtime, verification, công cụ scheduler và analyze M12 cùng bảng M14. Kiểm 750 UUID theo đúng thứ tự cả 4 lượt, cùng seed, 2 × 5/s, warm 15 s, offer 60 s, 150+600, 1.500 mốc Outbox mỗi lượt. Các cặp A và B khác đợt, dùng chênh nội cặp. M13 chỉ mô tả riêng.

| Cặp | Mô hình | Pending đầu → cuối offer | Cleanup cuối / HTTP cuối / settled sau offer (s) | IPv4 công việc B |
|---|---|---:|---:|---:|
| A | M1 | 26 → 114 | 13,63 / 13,75 / 17,98 | 554869 |
| A | M2 | 9 → 52 | 5,18 / 5,34 / 11,77 | 553537 |
| B | M1 | 20 → 101 | 11,42 / 11,43 / 14,95 | 551346 |
| B | M2 | 14 → 63 | 6,63 / 6,67 / 11,94 | 557435 |

Đếm tập UUID commit chưa cleanup mỗi 15 s, từ Outbox ban đầu rỗng. Cleanup cuối là mốc trace quan sát hàng logic về 0. HTTP cuối là max theo lần ghi cuối từng UUID, settled theo phases.jsonl. Mốc chuẩn cuối offer theo lịch Pi nên khác drain_start của controller. work_ip cộng hai chiều từ đầu warm đến mốc muộn hơn giữa cleanup và HTTP cuối, gồm warm, chia 750 khi chuẩn hóa. Cửa sổ phụ này chịu sai số UTC 138,60–141,61 ms tùy lượt và có thể cắt ACK TCP cuối. Giữ capture_ip toàn phiên M14 khi cần biên rộng. Chênh lệch byte đổi dấu giữa hai cặp.

Bàn giao M16 dùng p95 trực tiếp trên 600 UUID offer mỗi cặp từ m14_pairs.csv. A giảm từ 13,364 xuống 5,382 s, B từ 11,183 xuống 6,802 s. Cả hai M2 tăng tồn trong offer, dù thấp hơn M1. Trung bình tăng 46 hàng M2 và 84,5 M1 theo commit trừ cleanup, khác 44,5 và 83,5 theo xác nhận trong báo cáo cũ. Không đồng nhất ACK và cleanup. CPU tính toàn PID theo B06, 06 thiếu biên. Trình bày mô tả hai cặp ngắn, không kết luận ổn định hay tự phục hồi. M16 có thể dùng số lịch sử với giới hạn trên. Phần bằng chứng vật lý và thử lỗi đang chờ truy cập.

## Kiểm tra lại ngày 27/12/2026

TCP tới Pi và localhost vẫn trả EPERM, Docker từ chối truy cập, không thấy ttyUSB hoặc ttyACM. Thêm 0 lượt và 0 phút thiết bị. Chạy lại m15_lite.py và kiểm đủ 33 checksum manifest. Tổng hợp theo mô hình (bản cũ lưu riêng, xem m15_summary.csv) dùng trung bình số học hai lượt lịch sử mỗi bên. Mỗi bên lưu 1.200/1.200 bản tin offer tính theo run. Trung bình p95 từng lượt M1/M2 là 12,273/6,092 s. IPv4 trung bình gồm warm đến biên hoàn thành quan sát là 553.107,5/555.486 B. UUID lặp giữa lượt nên giữ khóa theo run.

## B16 · Đối soát bổ sung M12 ngày 27/12

Chạy `python3 -B docs/M15/recovery.py` từ gốc. [Bảng phục hồi](m15_recovery.csv) dùng hai run lịch sử riêng biệt. tools/runner.py dòng 360–389 kiểm pending_snapshot trước Compose stop -t 1 broker rồi start cùng Broker. 07 ngắt 31,45 s, 08 ngắt 30,99 s kèm restart Gateway. Dựng tập Outbox từ commit đến cleanup tại mốc yêu cầu dừng và outage_end theo UTC, có sai số liên máy và độ trễ gọi lệnh. Hai tập đầu có 4 và 12 UUID, hai tập cuối có 151 và 160. Mỗi run có 350/350 UUID qua commit Gateway, cleanup, commit Server, ACK Consumer, HTTP success, delivered và truy vấn Influx. Mỗi run có 351 server_commit và 350 HTTP success, một commit lặp theo UUID. Phục hồi tự động trong điều kiện này.

Tại yêu cầu dừng, không thấy UUID đã cleanup nhưng chưa có server_commit theo UTC. Thiếu snapshot queue Broker chứng minh tin đã PUBACK còn chờ Consumer. Hai lượt chỉ chứng minh phục hồi trong kịch bản có backlog. B16 còn thiếu cửa sổ sau PUBACK. Không tăng n B12. B13 và Node vẫn bị chặn, thêm 0 phút thiết bị. Lưu recovery_uuid.csv và recovery_manifest.json riêng tại ../DATN-evidence/M15-Lite/.
