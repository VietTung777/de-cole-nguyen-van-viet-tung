# Buổi 04 — Bài tập Tạo và Cải thiện dựa trên Kiến thức Nền tảng Python

Thực hành trên bộ dữ liệu thật GlobalMart Vietnam (`raw_data/products.csv` & `raw_data/orders_raw.csv`) theo đặc tả Module 1 (`Buổi 04 — Python 1: Nền tảng`).

## Cấu trúc thư mục

- `baseline_naive.py` — Phiên bản tạo ban đầu (Baseline) chứa các lỗi Python nền tảng phổ biến.
- `improved_fundamentals.py` — Phiên bản cải thiện tuân thủ chuẩn DE (`python-dev`, `AGENTS.md`).
- `test_fundamentals.py` — Bộ kiểm thử `unittest` xác minh từng hàm xử lý biên và dữ liệu thật.

## So sánh Tạo ban đầu (`baseline_naive.py`) vs Cải thiện (`improved_fundamentals.py`)

| Hạng mục nền tảng Python | `baseline_naive.py` (Trước cải thiện) | `improved_fundamentals.py` (Sau cải thiện) |
| :--- | :--- | :--- |
| **1. Làm sạch `unit_price` (`50.000` dòng)** | Chỉ `replace(",", "")` → rơi **265** dòng `PAID` chứa `"VND"` (trên tổng **423** dòng `"VND"`, **413** dòng dấu phẩy, **389** dòng thừa khoảng trắng = **1.225** dòng bẩn) | `clean_unit_price()` chuẩn hóa sạch toàn bộ **1.225** dòng giá bẩn về `int` VND |
| **2. Bẫy ép kiểu `bool("false")` (`products.csv`)** | Dùng `bool(row["is_active"])` → đếm sai **2.000 / 2.000** sản phẩm active | `parse_bool_flag()` phân biệt chính xác **1.950** active (`97.50%`) và **50** inactive (`is_active="false"`) |
| **3. `float` vs `Decimal` / `int` & Kiểm định giá trị** | Dùng `float`, không chặn `quantity <= 0` hay `discount_pct > 1.0` → doanh thu thuần sai thành `76,928,597,850.0 VND`; phát sinh sai số IEEE-754 trên **472/2.000** sản phẩm và **10.900/30.820** đơn `PAID` khi tính thuế | Dùng `Decimal`/`int` (`ROUND_HALF_UP`), chặn **231** đơn `PAID` lỗi (`136` `quantity <= 0`, `97` `discount_pct > 1.0`), doanh thu thuần chính xác **82,185,525,850 VND** (sau thuế **89,550,936,316.00 VND**) |
| **4. Định dạng báo cáo & Chuẩn kỹ thuật** | `print()` thô rời rạc | Định dạng bảng `f-string` căn lề, phân tách hàng nghìn `:,`, `logging` & `argparse` + `Path` |

## Cách chạy kiểm chứng

```powershell
# Chạy bản Baseline và bản Cải thiện
python buoi_04_python_fundamentals/baseline_naive.py
python buoi_04_python_fundamentals/improved_fundamentals.py

# Chạy Unit Tests (4/4 pass)
python -m unittest discover -s buoi_04_python_fundamentals -p "test_*.py" -v
```
