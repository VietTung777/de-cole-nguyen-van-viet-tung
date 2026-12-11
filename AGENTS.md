# AGENTS.md — GlobalMart Data Engineering Router & Standards

Tài liệu này định tuyến tự động (auto-routing) cho Antigravity khi làm việc trong repository `de-cole-nguyen-van-viet-tung` và quy định các tiêu chuẩn kỹ thuật bắt buộc cho hệ thống **GlobalMart Vietnam**.

---

## 1. Bảng định tuyến Skill tự động (Skill Routing Table)

Khi nhận bất kỳ yêu cầu nào từ người dùng, Agent **phải tự động đọc và tuân thủ** các `SKILL.md` tương ứng trong `.agents/skills/<skill-name>/SKILL.md` trước khi viết mã:

| Nhóm tác vụ (Task Intent) | Skill bắt buộc đọc (`.agents/skills/<name>/SKILL.md`) | Không dùng khi (Scope Guard) |
| :--- | :--- | :--- |
| **Python ETL, đối soát thanh toán, xử lý file (`CSV`, `JSONL`, `TXT`, `LOG`)** | `python-dev`, `building-ingestion-pipelines`, `implementing-data-quality-checks`, `writing-idempotent-transformations` | Không dùng cho truy vấn SQL/dbt thuần |
| **SQL Data Warehouse, bảng tổng hợp doanh thu, mô hình `dbt` (`stg_` -> `fct_`)** | `using-dbt-for-analytics-engineering`, `modeling-dimensional-data`, `optimizing-sql-queries`, `adding-dbt-unit-test` | Không dùng cho script Python đọc file local |
| **Tài liệu & kiểm thử mô hình `dbt`** | `adding-dbt-unit-test`, `maintaining-dbt-documentation` | Không dùng cho kiểm định dữ liệu Python-only |
| **Điều phối Airflow DAG** | `authoring-dags`, `testing-dags` | Không dùng cho script ETL độc lập |
| **Tối ưu lưu trữ Lakehouse / Databricks / Parquet** | `databricks-python-sdk`, `optimizing-parquet-storage` | Không dùng cho pipeline Python thuần local |
| **Rà soát code & PR Data Engineering** | `reviewing-data-pipeline-code` | Không dùng cho tác vụ ad-hoc SQL đơn lẻ |
| **Truy vấn phân tích dữ liệu ad-hoc** | `analyzing-data` | Không dùng để thiết kế bảng incremental production |

---

## 2. Quy chuẩn kỹ thuật Python ETL (GlobalMart Module 1)

1. **Hiệu năng & Cấu trúc dữ liệu:**
   - Dùng `set` cho kiểm tra tập hợp O(1) (ví dụ: `blacklist_customers.txt`).
   - Dùng `dict` cho bảng tra cứu join (`customers.csv`, `products.csv`) và khử trùng lặp theo khóa chính.
   - Đọc tệp lớn (`JSONL`, `LOG`) theo từng dòng (streaming) bằng context manager `with open(..., encoding="utf-8")`, tuyệt đối không để 1 dòng JSON lỗi làm sập toàn pipeline (cô lập lỗi bằng `try/except json.JSONDecodeError`).
   - Đo thời gian thực thi bằng `time.perf_counter()`.

2. **Độ chính xác nghiệp vụ & Dữ liệu bẩn (Silent Logic Bugs):**
   - **Last-Write-Wins Deduplication:** Khi một `order_id` xuất hiện nhiều lần, luôn giữ bản ghi có `order_timestamp` mới nhất (so sánh thời gian hợp lệ, giữ nguyên trạng thái cuối cùng như `PAID -> CANCELLED`).
   - **Làm sạch giá & tiền tệ:** Chuẩn hóa chuỗi giá (loại bỏ dấu phẩy `,`, chữ `VND`, khoảng trắng) về số nguyên `int` hoặc `Decimal`; không dùng `float` cho phép cộng tổng doanh thu lớn.
   - **Kiểm định dữ liệu (Quarantine Pattern):** Cô lập mọi đơn hàng vi phạm sang danh sách/tệp Quarantine kèm lý do thay vì xóa âm thầm:
     - `quantity <= 0`
     - `discount_pct < 0.0` hoặc `discount_pct > 1.0`
     - `order_timestamp` sai định dạng/ngày không hợp lệ hoặc vượt quá năm hiện hành (`> 2026-12-31`)
     - `customer_id` rỗng hoặc không tồn tại trong `customers.csv`
     - `customer_id` nằm trong `blacklist_customers.txt` (lọc bỏ theo chính sách rủi ro)
   - **Chuẩn hóa múi giờ:** Quy đổi mọi mốc thời gian (`paid_at` dạng `Z` / UTC hoặc offset khác) về múi giờ chuẩn Việt Nam `UTC+7` (`Asia/Ho_Chi_Minh`).
   - **Đối soát thanh toán 3 nhóm bất thường:** Phân tách tường minh `Missing Payment`, `Double Charge` (>= 2 giao dịch `SUCCESS`), và `Amount Mismatch` (tổng tiền thanh toán thực tế khác doanh thu thuần `net_amount`).

3. **Logging, Cấu hình & Bảo mật:**
   - Dùng thư viện `logging` chuẩn (`INFO`, `WARNING`, `ERROR`), **không** dùng `print()` để ghi nhật ký vận hành.
   - Không ghi cứng đường dẫn tuyệt đối (`C:\...`, `D:\...`); dùng đường dẫn tương đối (`Path`) hoặc `argparse`.

---

## 3. Quy chuẩn SQL Data Warehouse & dbt

1. **Phân tầng & Tường minh:** Tách lớp `stg_` (staging làm sạch & chuẩn hóa) -> `fct_` / `mart_` (fact tổng hợp); **cấm sử dụng `SELECT *`**.
2. **Tối ưu chi phí:** Cấu hình `materialized='incremental'`, `partition_by` theo ngày, và áp dụng Partition Pruning (`WHERE ...` theo cột phân vùng) khi chạy tăng trưởng.
3. **Chất lượng dữ liệu trong SQL:** Khử trùng lặp bằng `ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY order_timestamp DESC) = 1`, làm sạch đơn giá/kiểu dữ liệu, lọc đơn hợp lệ (`quantity > 0`, `discount_pct BETWEEN 0 AND 1`), và chuẩn hóa danh mục bằng `TRIM(LOWER(category))` (hoặc `INITCAP(TRIM(category))` nhất quán).
4. **Kiểm thử dữ liệu (Data Tests):** Luôn đi kèm khai báo kiểm thử `not_null`, `unique`, kiểm tra miền giá trị (`accepted_values` / range check) qua `schema.yml` hoặc truy vấn kiểm định.

---

## 4. Quy trình GitHub Flow & Kiểm soát dữ liệu

- Tuyệt đối không commit trực tiếp lên `main`; mọi thay đổi thực hiện trên nhánh tính năng (ví dụ `feat/...`) và gộp qua Pull Request (`Squash and merge`) với Conventional Commits (`feat:`, `chore:`, `docs:`, `fix:`).
- Tuyệt đối không commit dữ liệu thô hoặc nhị phân lớn (`raw_data/`, `data/raw/`, `*.parquet`, `*.tar`); luôn kiểm tra `.gitignore` trước khi `git add`.
