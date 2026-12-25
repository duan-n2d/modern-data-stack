MIN_SHARE = 0.5  # block a day with less than half the usual orders


def problem(con, day):
    """Return why this day must not be published, or None."""
    orders, bad_amounts, distinct_ids = con.execute(
        """SELECT count(*), count(*) FILTER (amount_cents IS NULL OR amount_cents < 0), count(DISTINCT order_id)
           FROM bronze_orders WHERE order_date = ?""",
        [day],
    ).fetchone()
    # Compare with raw counts, not with gold: gold may have gaps when days are backfilled.
    usual = con.execute(
        """SELECT median(n) FROM (
               SELECT count(*) AS n FROM bronze_orders
               WHERE order_date >= ?::DATE - 7 AND order_date < ?::DATE GROUP BY order_date)""",
        [day, day],
    ).fetchone()[0]
    if orders == 0:
        return "no orders"
    if bad_amounts:
        return f"{bad_amounts} of {orders} amounts are null or negative"
    if distinct_ids < orders:
        return f"{orders - distinct_ids} duplicate order ids"
    if usual is not None and orders < MIN_SHARE * usual:
        return f"{orders} orders, usually about {usual:.0f}"
    return None


def run(con, day):
    """Publish one day of gold_daily_revenue from bronze_orders. The scheduler calls this once per day."""
    reason = problem(con, day)
    if reason:
        con.execute("INSERT INTO job_runs VALUES (?, 'blocked', ?)", [day, reason])
        return
    # Replace the whole day in one transaction: readers see the old version or the new one, nothing in between.
    con.execute("BEGIN")
    con.execute("DELETE FROM gold_daily_revenue WHERE order_date = ?", [day])
    con.execute(
        """INSERT INTO gold_daily_revenue
           SELECT order_date, count(*), sum(amount_cents)
           FROM bronze_orders WHERE order_date = ? GROUP BY order_date""",
        [day],
    )
    con.execute("INSERT INTO job_runs VALUES (?, 'published', NULL)", [day])
    con.execute("COMMIT")
