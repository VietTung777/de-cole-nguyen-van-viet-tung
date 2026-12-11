-- Phiên B (With Skill): Mô hình dbt / Data Warehouse chuẩn hóa theo:
-- - `.agents/skills/using-dbt-for-analytics-engineering/SKILL.md`
-- - `.agents/skills/modeling-dimensional-data/SKILL.md`
-- - `.agents/skills/optimizing-sql-queries/SKILL.md`
-- - `.agents/skills/adding-dbt-unit-test/SKILL.md`

{{
    config(
        materialized='incremental',
        unique_key='daily_category_revenue_sk',
        partition_by={
            'field': 'order_date',
            'data_type': 'date',
            'granularity': 'day'
        },
        cluster_by=['category_normalized'],
        incremental_strategy='insert_overwrite',
        on_schema_change='sync_all_columns'
    )
}}

WITH stg_orders_raw AS (
    -- Tường minh danh sách cột (tuyệt đối không dùng SELECT *)
    -- Áp dụng Partition Pruning khi chạy incremental để tránh Full Table Scan
    SELECT
        TRIM(order_id) AS order_id,
        TRIM(customer_id) AS customer_id,
        TRIM(product_id) AS product_id,
        CAST(quantity AS INT64) AS quantity,
        CAST(
            REGEXP_REPLACE(UPPER(TRIM(CAST(unit_price AS STRING))), r'[^0-9.]', '')
            AS NUMERIC
        ) AS unit_price_vnd,
        CAST(discount_pct AS NUMERIC) AS discount_pct,
        SAFE.PARSE_TIMESTAMP('%Y-%m-%d %H:%M:%S', TRIM(order_timestamp)) AS order_ts,
        UPPER(TRIM(status)) AS order_status,
        UPPER(TRIM(channel)) AS sales_channel
    FROM {{ source('globalmart_raw', 'orders_raw') }}
    {% if is_incremental() %}
    WHERE DATE(SAFE.PARSE_TIMESTAMP('%Y-%m-%d %H:%M:%S', TRIM(order_timestamp)))
          >= DATE_SUB(_dbt_max_partition, INTERVAL 3 DAY)
    {% endif %}
),

stg_orders_dedup AS (
    -- Khử trùng lặp Last-Write-Wins theo order_timestamp mới nhất
    SELECT
        order_id,
        customer_id,
        product_id,
        quantity,
        unit_price_vnd,
        discount_pct,
        order_ts,
        DATE(order_ts) AS order_date,
        order_status,
        sales_channel,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY order_ts DESC
        ) AS rn
    FROM stg_orders_raw
    WHERE order_ts IS NOT NULL
      AND order_ts <= TIMESTAMP('2026-12-31 23:59:59')
),

stg_valid_orders AS (
    -- Kiểm định chất lượng dữ liệu & lọc bỏ đơn hàng không hợp lệ / blacklist
    SELECT
        o.order_id,
        o.customer_id,
        o.product_id,
        o.quantity,
        o.unit_price_vnd,
        o.discount_pct,
        o.order_date,
        o.order_status,
        o.sales_channel,
        ROUND(o.quantity * o.unit_price_vnd * (1 - o.discount_pct), 0) AS net_amount_vnd
    FROM stg_orders_dedup AS o
    INNER JOIN {{ source('globalmart_raw', 'customers') }} AS c
        ON o.customer_id = TRIM(c.customer_id)
    LEFT JOIN {{ source('globalmart_raw', 'blacklist_customers') }} AS b
        ON o.customer_id = TRIM(b.customer_id)
    WHERE o.rn = 1
      AND o.quantity > 0
      AND o.discount_pct BETWEEN 0 AND 1
      AND b.customer_id IS NULL
      AND o.order_status = 'PAID'
),

stg_products AS (
    -- Chuẩn hóa danh mục sản phẩm bằng TRIM(LOWER(category))
    SELECT
        TRIM(product_id) AS product_id,
        TRIM(sku) AS sku,
        TRIM(product_name) AS product_name,
        TRIM(LOWER(category)) AS category_normalized,
        CAST(unit_price_vnd AS NUMERIC) AS catalog_unit_price_vnd,
        CAST(is_active AS BOOL) AS is_active
    FROM {{ source('globalmart_raw', 'products') }}
),

fct_daily_category_revenue AS (
    SELECT
        CONCAT(CAST(o.order_date AS STRING), '|', p.category_normalized) AS daily_category_revenue_sk,
        o.order_date,
        p.category_normalized,
        COUNT(DISTINCT o.order_id) AS total_paid_orders,
        SUM(o.quantity) AS total_units_sold,
        SUM(o.net_amount_vnd) AS net_revenue_vnd
    FROM stg_valid_orders AS o
    INNER JOIN stg_products AS p
        ON o.product_id = p.product_id
    GROUP BY
        o.order_date,
        p.category_normalized
)

SELECT
    daily_category_revenue_sk,
    order_date,
    category_normalized,
    total_paid_orders,
    total_units_sold,
    net_revenue_vnd
FROM fct_daily_category_revenue;
