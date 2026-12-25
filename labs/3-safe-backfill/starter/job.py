def run(con, day):
    """Publish one day of gold_daily_revenue from bronze_orders. The scheduler calls this once per day."""
    con.execute(
        """INSERT INTO gold_daily_revenue
           SELECT order_date, count(*), sum(amount_cents)
           FROM bronze_orders WHERE order_date = ? GROUP BY order_date""",
        [day],
    )
    con.execute("INSERT INTO job_runs VALUES (?, 'published', NULL)", [day])
