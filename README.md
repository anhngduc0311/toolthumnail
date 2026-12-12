# Video Thumbnail Studio (Python)

Công cụ Desktop tạo ảnh Thumbnail từ video (hoặc ảnh tĩnh) với giao diện xem trước trực tiếp và kéo-thả nhiều lớp chữ.

## Tính năng chính
- **Tách khung hình từ Video**: Tua chọn frame thủ công (`-5s`, `-1s`, `-1f`, `+1f`, `+1s`, `+5s` hoặc thanh trượt) và **Tự động chọn Top 5 Frame đẹp nhất** dựa trên độ nét, ánh sáng và độ tương phản.
- **Nhiều lớp Text độc lập**: Hỗ trợ tiêu đề chính, phụ đề, badge/nhãn; thêm, nhân bản, ẩn/hiện, sắp xếp thứ tự lớp và kéo-thả trực tiếp vị trí trên khung xem trước.
- **Tùy chỉnh Text toàn diện**: Font chữ (hỗ trợ tiếng Việt, tự nhận font Windows và thư mục `fonts/`), cỡ chữ, Đậm/Nghiêng/IN HOA, căn lề, xoay góc, giãn dòng, màu chữ, viền (stroke), đổ bóng mờ (drop shadow), khung nền bo góc (box/badge), cùng 4 bộ style nhanh.
- **Tỷ lệ khung hình & Chỉnh ảnh**: Hỗ trợ `16:9 YouTube (1280x720)`, `16:9 Full HD (1920x1080)`, `9:16 Shorts/TikTok (1080x1920)`, `1:1 Vuông (1080x1080)` và `Gốc`; chế độ `Cắt vừa khung (Fill)` hoặc `Nền mờ (Blur Fit)`; chỉnh sáng, tương phản, bão hòa, tối viền (vignette), phủ tối đáy ảnh.
- **Lưu / Tải Preset (.json)** để tái sử dụng bố cục cho nhiều video và **Xuất ảnh PNG / JPG / WebP**.

## Cài đặt & Chạy

```powershell
pip install -r requirements.txt
python main.py
```

## Thêm font tùy chỉnh
Tạo thư mục `fonts/` cùng cấp với `main.py` và chép các file `.ttf` hoặc `.otf` vào đó, tool sẽ tự động nhận diện khi khởi động.

## Phím tắt
- `Ctrl + O`: Mở file video
- `Ctrl + S`: Xuất ảnh thumbnail
- `Phím mũi tên`: Dịch chuyển nhẹ lớp text đang chọn

