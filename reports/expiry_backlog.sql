WITH held AS (
    SELECT sku, quantity, expires_at,
           TO_TIMESTAMP(expires_at) <= statement_timestamp() AS overdue
    FROM sh_reservations
    WHERE state = 'held'
),
stock_summary AS (
    SELECT sku,
           SUM(quantity) AS held_units,
           SUM(CASE WHEN overdue THEN 1 ELSE 0 END) AS overdue_holds,
           SUM(CASE WHEN overdue THEN quantity ELSE 0 END) AS overdue_units,
           MIN(expires_at) AS first_expiry
    FROM held
    GROUP BY sku
)
SELECT p.sku, p.available, p.reserved,
       s.overdue_holds, s.overdue_units,
       TO_TIMESTAMP(s.first_expiry) AS oldest_due,
       CASE
           WHEN s.held_units <> p.reserved THEN 'check_counters'
           WHEN p.available = 0 THEN 'stockout'
           ELSE 'delayed_release'
       END AS priority
FROM sh_products p
JOIN stock_summary s ON p.sku = s.sku
WHERE s.overdue_holds > 0
ORDER BY (s.held_units <> p.reserved) DESC, (p.available = 0) DESC,
         s.first_expiry, p.sku;
