# Maya Toolset Manager (bản đầu, Maya 2022+ chạy Python 3)
## Cài đặt
Giải nén, kéo `install.py` vào viewport Maya, bấm nút MTM trên Shelf.
Dữ liệu nằm ở `<Documents>/maya/mtm_data` (không bị ghi đè khi cập nhật).

## Đã viết (chưa kiểm thử trong Maya)
Tab, Group, icon toolbar, Edit/Done, import nhiều Shelf Button, import .py/.mel,
đổi tên/icon, sắp xếp và chuyển Group bằng menu chuột phải, cỡ icon, khoảng cách,
dockable/floating qua workspaceControl, JSON có backup.

## Chưa làm
Drag & Drop (cả từ Maya Shelf), Plugin Scanner, Adapter (GS Tool Box, Zoo Tools,
Bonus Tools) và hướng dẫn viết Adapter, migration giữa các version,
Add/Edit command thủ công. Double-click command và menu chuột phải của Shelf Button
chưa chạy được (double-click command chỉ được lưu lại).
Script import được lưu nội dung; script dùng `__file__` có thể lỗi.

## Test report
- Tự động (ngoài Maya): cú pháp, lưu/đọc/khôi phục config.
- Trong Maya: CHƯA chạy. Cần thử: mở/đóng, dock/float, import 1 và nhiều button,
  icon, chạy Python/MEL, chuyển Group, tạo/xóa Tab/Group, restart Maya.

## Chuyển sang máy khác
Máy cũ: Edit > Setup… > Export (file `.mtm`). Máy mới: cài MTM, Edit > Setup… > Import.
File gồm Tab, Group, lệnh, script đã import, icon đã copy, cỡ icon và khoảng cách.
KHÔNG gồm plugin và các file mà lệnh gọi tới: cần cài lại trên máy mới.
Trạng thái cửa sổ Maya không được xuất.
