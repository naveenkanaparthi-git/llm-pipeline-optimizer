-- Sample slow queries for testing the LLM Pipeline Optimizer
-- Run: llm-optimizer optimize data/sample/slow_queries.sql

-- Query 1: SELECT * anti-pattern with leading wildcard
SELECT *
FROM customers
WHERE email LIKE '%@gmail.com'
  AND YEAR(created_at) = 2024;

-- Query 2: Multiple joins with cartesian product risk
SELECT o.*, c.*, p.*
FROM orders o
JOIN customers c ON o.customer_id = c.id
JOIN products p ON o.product_id = p.id
JOIN categories cat ON p.category_id = cat.id
WHERE o.status NOT IN (
    SELECT DISTINCT status
    FROM cancelled_orders
    WHERE cancelled_at > '2024-01-01'
)
ORDER BY o.created_at DESC;

-- Query 3: Inefficient aggregation
SELECT
    customer_id,
    COUNT(DISTINCT order_id) AS order_count,
    SUM(amount) AS total_spent,
    AVG(amount) AS avg_order
FROM (
    SELECT *
    FROM orders
    WHERE YEAR(created_at) = 2024
) sub
GROUP BY customer_id
HAVING SUM(amount) > 1000
ORDER BY total_spent DESC;

-- Query 4: Window function without partition index
SELECT
    id,
    product_id,
    amount,
    ROW_NUMBER() OVER (ORDER BY created_at DESC) AS rn,
    SUM(amount) OVER (PARTITION BY customer_id) AS customer_total
FROM orders
WHERE status = 'completed';
