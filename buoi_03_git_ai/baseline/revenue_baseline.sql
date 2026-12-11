-- Phiên A (Baseline): Truy vấn SQL phẳng không có Skill & AGENTS.md
-- Hạn chế điển hình: không phân tầng stg_/fct_, không incremental/partition_by,
-- không khử trùng lặp ROW_NUMBER(), không chuẩn hóa category, không làm sạch unit_price.

SELECT
    DATE(o.order_timestamp) AS order_date,
    p.category,
    COUNT(o.order_id) AS total_orders,
    SUM(o.quantity * CAST(o.unit_price AS NUMERIC) * (1 - o.discount_pct)) AS net_revenue
FROM orders_raw AS o
JOIN products AS p
    ON o.product_id = p.product_id
WHERE o.status = 'PAID'
GROUP BY
    DATE(o.order_timestamp),
    p.category
ORDER BY
    order_date,
    net_revenue DESC;
