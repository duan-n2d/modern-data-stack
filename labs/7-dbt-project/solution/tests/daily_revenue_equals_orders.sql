-- A join must not change the total. Compare with the table before the join.
select report.cents as report_cents, orders.cents as orders_cents
from (select sum(revenue_cents) as cents from {{ ref('daily_revenue') }}) as report
cross join (select sum(amount_cents) as cents from {{ ref('fct_orders') }} where status <> 'cancelled') as orders
where report.cents is distinct from orders.cents
