-- One row per order day. Finance reads this table.
select
    cast(o.ordered_at as date) as order_date,
    count(distinct o.order_id) as orders,   -- distinct, because the count was too high after we added payments
    cast(sum(o.amount_cents) as bigint) as revenue_cents,
    cast(coalesce(sum(p.paid_cents), 0) as bigint) as paid_cents
from {{ ref('fct_orders') }} as o
left join {{ ref('stg_payments') }} as p on p.order_id = o.order_id
where o.status <> 'cancelled'
group by 1
