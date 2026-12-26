-- One row per version of an order. The shop sends a new version after every change.
{{ config(materialized='view') }}

select
    order_id,
    customer_id,
    status,
    amount_cents,
    ordered_at,
    updated_at,   -- when the shop changed the order
    loaded_at     -- when the version reached us
from {{ source('raw', 'orders') }}
