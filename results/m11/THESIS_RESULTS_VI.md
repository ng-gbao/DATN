# Kết quả thực nghiệm M11

Đề tài **Xây dựng hệ thống gồm IoT Node, IoT Gateway và Server**.

**Trạng thái PARTIAL.** M0 xử lý tập trung trên Ubuntu, còn M1 áp dụng luật tĩnh tại Raspberry Pi. Đã đối soát 60 mẫu từ Node vật lý trong cửa sổ 600 giây. Chu kỳ ghi nhận trung vị 10.007 giây. Dấu thời gian nguồn không đại diện cho thời điểm phát MQTT.

## RQ1. Lưu lượng và vị trí xử lý

Thay đổi lưu lượng là phần trăm chênh lệch M1 so với M0 trong cửa sổ phát tải. Giá trị âm thể hiện lưu lượng IP đo được thấp hơn ở M1.

| Kịch bản | Số cặp | Trung vị (%) | Khoảng (%) |
|---|---:|---:|---:|
| clean | 3 | -17.78 | -20.37 to -17.45 |
| mixed | 3 | -35.21 | -45.57 to -33.80 |
| noisy | 2 | -53.73 | -54.29 to -53.16 |

Tổng byte là độ dài gói IPv4 quan sát tại wlan0, bao gồm cả hai chiều. Kết quả không đo thời gian chiếm kênh Wi‑Fi hay phân tách chính xác TLS. Các cấu hình thiếu cặp không được suy diễn. Sai số đồng hồ LAN phải được xét khi so sánh độ trễ qua hai máy.

## RQ2. Giới hạn và phục hồi

Có 2 lượt quét tải M1 hoàn chỉnh ghi nhận từ chối do hạn mức. Tải bị từ chối theo luật không phải bản ghi đã chấp nhận nhưng bị mất. Có 8 lượt M1 quan sát thấy thời gian đợi ingress chồng lấn với công việc chuyển tiếp. Đây là căn cứ chẩn đoán theo từng lượt, chưa chứng minh giới hạn phần cứng hay nghẽn thẻ SD.

Báo cáo chi tiết lưu riêng số liệu từng cặp, kết quả nối UUID vào InfluxDB, các phép thử không hoàn thành và điều kiện diễn giải. Không triển khai M2 trong M11.
