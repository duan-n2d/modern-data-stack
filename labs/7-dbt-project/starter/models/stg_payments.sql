-- One row per payment. A customer can split an order over several payments.
{{ config(materialized='view') }}

select
    payment_id,
    order_id,
    paid_cents
from {{ source('raw', 'payments') }}
