-- Run after build_analysis.py loads raw_invoice_lines from the original workbook.
-- Monetary values use units of 1/10,000 GBP so fractional unit prices stay exact.

CREATE VIEW classified_lines AS
SELECT *,
       substr(invoice_date, 1, 7) AS month,
       CASE
           WHEN invoice GLOB 'C[0-9][0-9][0-9][0-9][0-9][0-9]'
                AND quantity < 0 AND price_units > 0 THEN 'cancellation'
           WHEN invoice GLOB '[0-9][0-9][0-9][0-9][0-9][0-9]'
                AND quantity > 0 AND price_units > 0 THEN 'positive'
           ELSE 'excluded'
       END AS category,
       abs(quantity * price_units) AS value_units
FROM raw_invoice_lines;

-- The source begins on December 1, 2010 and ends on December 9, 2011.
-- Include December 2010 through November 2011. The last December is partial.
CREATE VIEW complete_month_lines AS
SELECT *
FROM classified_lines
WHERE month >= '2010-12' AND month < '2011-12';

CREATE VIEW scenario_lines AS
SELECT 'recorded' AS scenario, * FROM complete_month_lines
UNION ALL
SELECT 'without_pair' AS scenario, * FROM complete_month_lines
WHERE month = '2011-01' AND invoice NOT IN ('541431', 'C541433');

CREATE VIEW monthly_totals AS
SELECT scenario, month,
       sum(value_units) FILTER (WHERE category = 'positive') AS positive_units,
       sum(value_units) FILTER (WHERE category = 'cancellation') AS cancellation_units,
       count(DISTINCT invoice) FILTER (WHERE category = 'cancellation') AS cancellation_invoices,
       count(*) FILTER (WHERE category = 'cancellation') AS cancellation_lines,
       sum(value_units) FILTER (WHERE category = 'cancellation') * 100.0 /
           nullif(sum(value_units) FILTER (WHERE category = 'positive'), 0) AS rate
FROM scenario_lines
GROUP BY scenario, month;

CREATE VIEW cancellation_invoice_rank AS
WITH invoices AS (
    SELECT scenario, month, invoice, sum(value_units) AS value_units
    FROM scenario_lines
    WHERE category = 'cancellation'
    GROUP BY scenario, month, invoice
)
SELECT *, row_number() OVER (
    PARTITION BY scenario, month ORDER BY value_units DESC, invoice
) AS invoice_rank
FROM invoices;

CREATE VIEW monthly_summary AS
SELECT t.*, r.invoice AS largest_invoice, r.value_units AS largest_invoice_units,
       (SELECT sum(i.value_units)
        FROM cancellation_invoice_rank AS i
        WHERE i.scenario = t.scenario AND i.month = t.month AND i.invoice_rank <= 5)
           * 100.0 / nullif(t.cancellation_units, 0) AS top_five_share
FROM monthly_totals AS t
LEFT JOIN cancellation_invoice_rank AS r
  ON r.scenario = t.scenario AND r.month = t.month AND r.invoice_rank = 1;

CREATE VIEW cancellation_products AS
WITH products AS (
    SELECT scenario, month, stock_code,
           sum(value_units) AS value_units,
           count(*) AS line_count,
           count(DISTINCT invoice) AS invoice_count
    FROM scenario_lines
    WHERE category = 'cancellation'
    GROUP BY scenario, month, stock_code
)
SELECT *, row_number() OVER (
    PARTITION BY scenario, month ORDER BY value_units DESC, stock_code
) AS product_rank
FROM products;
