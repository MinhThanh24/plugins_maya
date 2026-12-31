# Maya Toolset Manager (bản đầu, Maya 2022+ chạy Python 3)
## Cài đặt
Giải nén, kéo `install.py` vào viewport Maya, bấm nút MTM trên Shelf.
Dữ liệu nằm ở `<Documents>/maya/mtm_data` (không bị ghi đè khi cập nhật).

## Chức năng
Tab, Group, icon toolbar, Edit/Done, import nhiều Shelf Button, import .py/.mel,
đổi tên/icon, sắp xếp và chuyển Group bằng menu chuột phải, cỡ icon, khoảng cách,
dockable/floating qua workspaceControl, JSON có backup.

## Chưa làm
Drag & Drop (cả từ Maya Shelf), Plugin Scanner, Adapter (GS Tool Box, Zoo Tools,
Bonus Tools) và hướng dẫn viết Adapter, migration giữa các version,
Add/Edit command thủ công. Double-click command và menu chuột phải của Shelf Button
chưa chạy được (double-click command chỉ được lưu lại).
MTM đặt `__file__` cho script Python có đường dẫn nguồn khi chạy lệnh.

## Chuyển tool sang máy khác

Cập nhật MTM trên cả hai máy và mở lại Maya trước khi chuyển.

1. Trên máy cũ, chọn **Edit → Setup… → Export Full Setup…**.
2. Chọn từng tool để xem file và cảnh báo. Dùng **Bổ sung thư mục** để thêm thư viện, preset hoặc tài nguyên còn thiếu. MTM quét cả thư mục con. Tránh chọn cả ổ đĩa hoặc thư mục có dữ liệu riêng tư. Kiểm tra quyền phân phối trước khi chia sẻ gói.
3. Chọn **Xuất…** để lưu một file `MTM_Setup.mtm`. Gói có thể chứa đường dẫn máy cũ, mã nguồn và file nhị phân.
4. Trên máy mới, chọn **Edit → Setup… → Import setup / Full Setup…**. Chỉ mở gói tin cậy. Chọn thư mục cha, ví dụ `D:/MTM`. MTM tự tạo `Setup_01`, `Setup_02`… Giữ các thư mục này sau khi import.
5. Chọn **Thêm** để giữ bố cục hiện tại hoặc **Thay thế** để dùng bố cục trong gói. MTM sao lưu cấu hình cũ trong `mtm_data/backups`. Mở phần chi tiết nếu có cảnh báo.

**Export setup cơ bản** giữ định dạng cũ gồm tab, group, lệnh, icon đã copy và tùy chọn giao diện. Dùng Full Setup để mang theo file ngoài. Cả hai chế độ đều bỏ qua vị trí cửa sổ Maya.

### Giới hạn

MTM phân tích tĩnh các import Python, source MEL, loadPlugin và tham chiếu file. Kiểm tra thủ công đường dẫn ghép lúc chạy, biến môi trường, cấu hình đặc thù và các lệnh gọi muộn sau khi tool đã mở. Cảnh báo không đảm bảo phát hiện mọi file thiếu. Chỉ các đường dẫn nhận diện được trên bản sao mới được sửa.

Plugin nhị phân có thể cần đúng phiên bản Maya, DLL, bộ cài hoặc license riêng. MTM không tự cài license. Nếu Python đã nạp module trùng tên từ thư mục khác, khởi động lại Maya rồi chạy bộ cần dùng trước.

### Kiểm thử

Từ thư mục MTM, chạy `mayapy -B -m unittest discover -s tests`. Dùng `mayapy -B tests/maya_full_smoke.py` với MAYA_APP_DIR tạm để kiểm tra Python và MEL trong hai phiên Maya standalone. Bài thử dùng thư mục tạm của hệ thống làm nguồn và thư mục làm việc làm đích.
