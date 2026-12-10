# Báo cáo Đối chứng A/B: Hiệu quả Agent Skills & Định tuyến Tự động trên Antigravity

**Dự án:** GlobalMart Vietnam — Module 1 (`raw_data/` gồm 50.000 đơn hàng, 15.000 khách hàng, 2.000 sản phẩm, 1.500 blacklist, 29.978 sự kiện thanh toán)  
**Nhánh thực nghiệm:** `feat/buoi-03-skill-benchmark`  
**Cấu hình Phiên B:** 15 DE Agent Skills đặt phẳng tại `.agents/skills/<skill-name>/SKILL.md` (từ 4 repo: `astronomer/agents`, `databricks-solutions/ai-dev-kit`, `Unknown-333/awesome-data-engineering-skills`, `dbt-labs/dbt-agent-skills`) + bộ định tuyến [AGENTS.md](../../AGENTS.md).

---

## 1. Nhiệm vụ 1 — Đối chứng Python ETL & Đối soát thanh toán

- **Phiên A (Baseline):** [baseline/etl_baseline.py](baseline/etl_baseline.py)
- **Phiên B (With Skill):** [with_skill/etl_with_skill.py](with_skill/etl_with_skill.py)

### Bảng đối chiếu định lượng thực tế (chạy trên `raw_data/`)

| STT | Tiêu chí kỹ thuật | Phiên A (Baseline) | Phiên B (With Skill) | Kết quả đo thực tế / Chuẩn đối chiếu |
| :---: | :--- | :---: | :---: | :--- |
| **1** | **Kích hoạt tự động (`AGENTS.md` & `SKILL.md`)** | Không | Có | Tự động định tuyến tới `python-dev`, `building-ingestion-pipelines`, `implementing-data-quality-checks`, `writing-idempotent-transformations` (xem `proof_auto_routing.png`) |
| **2** | **Cấu trúc dữ liệu & Hiệu năng (`time.perf_counter()`)** | **0.6260 s** (`list` O(N) cho blacklist) | **0.4091 s** (`set` & `dict` O(1)) | Đạt mục tiêu **< 0.5 s** (nhanh hơn ~34.6% dù xử lý đầy đủ validation, `Decimal`, UTC+7 và đối soát 3 nhóm) |
| **3** | **Khử trùng lặp Last-Write-Wins** | Chưa đạt (First-Seen-Wins, giữ nhầm trạng thái `PAID` cũ) | **Đạt** | Còn đúng **48.800 `order_id`** duy nhất; xử lý đúng toàn bộ đơn `PAID → CANCELLED` (**336** đơn theo timestamp mới nhất trên bộ dữ liệu hiện tại) |
| **4** | **Kiểm định dữ liệu bẩn (Quarantine)** | Chưa đạt (bỏ rơi ngầm **241** đơn giá có chữ `VND`; cho lọt **204** đơn doanh thu âm/0: `120` `quantity <= 0`, `86` `discount_pct > 1.0`) | **Đạt** | Làm sạch toàn bộ chuỗi tiền (`1,250,000`, `2490000 VND`) bằng `Decimal`/`int`; cô lập đúng **220** `quantity <= 0`, **150** `discount_pct > 1.0`, **135** ngày lỗi/tương lai sau dedup (**140** ở raw), **180** thiếu/sai `customer_id`, **4.933** đơn thuộc blacklist |
| **5** | **Chịu lỗi Streaming (`JSONL`) & Múi giờ** | Chưa đạt (nuốt lỗi không cảnh báo, không quy đổi `UTC+7`) | **Đạt** | Streaming từng dòng an toàn, cô lập **18** dòng JSON hỏng (`WARNING`); quy đổi **9.044** sự kiện `UTC (Z)` trên bộ `payment_events.jsonl` về `UTC+7` |
| **6** | **Đối soát thanh toán 3 nhóm bất thường** | Chưa đạt (gộp chung **717** bất thường không phân loại) | **Đạt** | Tách rõ 3 nhóm trên **26.820** đơn `PAID` hợp lệ (không thuộc blacklist): **219 Missing Payment**, **118 Double Charge**, **144 Amount Mismatch** |
| **7** | **Kỹ thuật Logging & Đường dẫn** | `print()`, không có `argparse` | **`logging` (`INFO`/`WARNING`) + `Path` + `argparse`** | Không ghi cứng đường dẫn tuyệt đối; log rõ ràng từng pha ETL |

> **Ghi chú minh bạch số liệu:**
> - Tổng doanh thu thuần Phiên A báo cáo là **67.835.561.900 VND** (sai lệch **-4.114.459.550 VND** so với doanh thu đúng **71.950.021.450 VND** của Phiên B do bỏ sót 241 đơn hợp lệ có chuỗi `"VND"` và tính cả các đơn `discount_pct > 1.0` gây âm tiền).
> - Khi đối chiếu trên toàn bộ đơn `PAID` hợp lệ trước khi loại blacklist, số liệu bất thường là `252 Missing Payment`, `129 Double Charge`, `160 Amount Mismatch`; sau khi loại bỏ đơn thuộc blacklist theo đúng quy tắc nghiệp vụ GlobalMart (Rule 3 & Rule 5), số liệu chuẩn trên đơn hợp lệ là `219 Missing Payment`, `118 Double Charge`, `144 Amount Mismatch`.

---

## 2. Nhiệm vụ 2 — Đối chứng SQL Data Warehouse / dbt

- **Phiên A (Baseline):** [baseline/revenue_baseline.sql](baseline/revenue_baseline.sql)
- **Phiên B (With Skill):** [with_skill/revenue_with_skill.sql](with_skill/revenue_with_skill.sql) + [with_skill/schema.yml](with_skill/schema.yml)

| STT | Tiêu chí kiến trúc SQL / Data Warehouse | Phiên A (Baseline) | Phiên B (With Skill) | Chuẩn đạt được khi có Skill |
| :---: | :--- | :---: | :---: | :--- |
| **1** | **Phân tầng `stg_` → `fct_` & Cột tường minh** | Chưa đạt | **Đạt** | Tách rõ `stg_orders_raw` → `stg_orders_dedup` → `stg_valid_orders` → `stg_products` → `fct_daily_category_revenue`, không dùng `SELECT *` |
| **2** | **Tối ưu chi phí (`Incremental` & `Partition Pruning`)** | Chưa đạt | **Đạt** | Khai báo `materialized='incremental'`, `partition_by` theo `order_date` (day), `cluster_by=['category_normalized']`, lọc `_dbt_max_partition` khi chạy incremental |
| **3** | **Chất lượng dữ liệu trong SQL** | Chưa đạt | **Đạt** | `ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY order_ts DESC) = 1`, làm sạch `unit_price` bằng `REGEXP_REPLACE`, chuẩn hóa `TRIM(LOWER(category))`, lọc `quantity > 0` và `discount_pct BETWEEN 0 AND 1` |
| **4** | **Kiểm thử dữ liệu (`Data Tests`)** | Chưa đạt | **Đạt** | Sinh kèm `schema.yml` với `not_null`, `unique`, `accepted_values` cho 7 danh mục chuẩn hóa và `unit_tests` mô phỏng `PAID → CANCELLED` |

---

## 3. Nhận xét 3 khác biệt lớn nhất giữa Phiên A và Phiên B

1. **Ngăn chặn Silent Logic Bugs & Sai lệch tài chính hơn 4,1 tỷ VND:**  
   Ở Phiên A, AI không có checklist kiểm định chất lượng dữ liệu nên chọn cách bỏ qua lỗi `ValueError` khi ép kiểu giá tiền chứa `"VND"`, đồng thời không chặn `quantity <= 0` hoặc `discount_pct > 1.0`. Kết quả là pipeline chạy vẫn ra số nhưng sai lệch tới **4,11 tỷ VND**. Khi có bộ skill (`implementing-data-quality-checks`, `python-dev`), AI chủ động làm sạch đơn giá về `int`/`Decimal` và cô lập bản ghi vi phạm qua cơ chế Quarantine.

2. **Độ chính xác luồng nghiệp vụ (Last-Write-Wins & 3 nhóm đối soát):**  
   Ở Phiên A, AI mặc định khử trùng lặp theo thứ tự xuất hiện đầu tiên (`if oid not in dedup`), làm giữ lại các đơn từng `PAID` nhưng sau đó đã `CANCELLED`, và chỉ gán 1 mức `paid_amount` cuối cùng khi đọc `payment_events.jsonl`. Với `writing-idempotent-transformations` và `building-ingestion-pipelines`, Phiên B dùng khóa thời gian mới nhất (`Last-Write-Wins`), chuẩn hóa múi giờ `UTC+7`, và phân loại tách bạch `Missing Payment`, `Double Charge`, `Amount Mismatch`.

3. **Kiến trúc Production-ready cho cả Python và SQL/dbt:**  
   Thay vì viết code ad-hoc (`print()`, `list` O(N) gây chậm `0.6260s`, truy vấn SQL phẳng quét toàn bảng), hệ thống có Skill và `AGENTS.md` tự động áp dụng cấu trúc dữ liệu `set`/`dict` (`0.4091s` < `0.5s`), `logging` chuẩn, cấu hình `incremental` + `partition_by` để giảm chi phí kho dữ liệu, và đi kèm `schema.yml` (`not_null`, `unique`, `accepted_values`, `unit_tests`) sẵn sàng cho CI/CD.
