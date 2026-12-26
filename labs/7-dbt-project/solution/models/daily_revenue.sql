-- One row per order day. Finance reads this table.
with paid as (  -- one row per order before the join, so the join cannot multiply orders
    select order_id, sum(paid_cents) as paid_cents
    from {{ ref('stg_payments') }}
    group by order_id
)

select
    cast(o.ordered_at as date) as order_date,
    count(*) as orders,
    cast(sum(o.amount_cents) as bigint) as revenue_cents,
    cast(coalesce(sum(p.paid_cents), 0) as bigint) as paid_cents
from {{ ref('fct_orders') }} as o
left join paid as p on p.order_id = o.order_id
where o.status <> 'cancelled'
group by 1
