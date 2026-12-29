# Loop Resampler v01

**Chưa chạy trong Maya.** Mới kiểm tra cú pháp và phần toán đường cong. Dành cho Maya 2022 trở lên.

## Cài đặt
1. Chép thư mục `loop_resampler` vào `Documents/maya/scripts/`.
2. (Tuỳ chọn) Chép `plug-ins/loop_resampler_plugin.py` vào `Documents/maya/<phiên bản>/plug-ins/`, bật trong Plug-in Manager, gọi bằng lệnh MEL `loopResampler`.

Mở trong tab Python:
```python
import loop_resampler
loop_resampler.show()
```

## Cách dùng
1. Double-click một cạnh để chọn loop, giữ Shift để chọn thêm. Hoặc bấm **Select Parallel Loops** để lấy mọi loop song song.
2. Nhập Vertex count. **Follow curvature** đặt đỉnh theo đường cong đi qua các điểm gốc.
3. **Preview**, rồi **Apply** hoặc **Cancel**.

Tăng số đỉnh: chèn edge loop cắt ngang. Giảm: xoá edge loop cắt ngang. Lưới quad được giữ nguyên.

**Triangulate / Quadrangulate:** chọn mesh hoặc mặt rồi bấm. Quad angle là góc tối đa để ghép hai tam giác.

## Giới hạn
- Cần lưới quad sạch. Pole, tam giác, n-gon có thể làm loop dừng và tool báo lỗi (thay đổi được hoàn tác).
- Chỉ các loop được chọn được chia đều lại. Muốn cả lưới đều thì dùng Select Parallel Loops.
- Xoá loop có thể làm mất chi tiết hình dạng và làm lệch UV. Texture có thể giãn khi đỉnh di chuyển.
- Các loop cắt nhau không dùng cùng lúc được. Chậm trên mesh rất lớn.
