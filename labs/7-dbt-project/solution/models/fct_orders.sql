-- One row per order: its latest version.
{{ config(materialized='incremental', unique_key='order_id', on_schema_change='fail') }}

select
    order_id,
    customer_id,
    status,
    amount_cents,
    ordered_at,
    updated_at,
    loaded_at
from {{ ref('stg_orders') }}
{% if is_incremental() %}
-- The shop can be three days late. The coalesce loads everything when the table exists but is still empty.
where updated_at >= (select coalesce(max(updated_at) - interval 3 day, '1900-01-01') from {{ this }})
{% endif %}
qualify row_number() over (partition by order_id order by updated_at desc) = 1
