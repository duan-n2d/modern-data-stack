-- Orders that are missing from fct_orders, or older there than in staging.
select s.order_id
from {{ ref('stg_orders') }} as s
left join {{ ref('fct_orders') }} as f on f.order_id = s.order_id
where f.order_id is null or f.updated_at < s.updated_at
