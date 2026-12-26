"""What leaves the warehouse, and for whom.

Every function gets `con`, a DuckDB connection to the warehouse. The first three write tables into `share`, an empty
database file that is attached to `con` and is then handed to one audience. That audience can read all of it.
"""


def analytics(con, key: bytes):
    """For the data analysts: behaviour, but no identities. `key` is a secret that only this job knows."""
    con.execute("""
        CREATE TABLE share.customers AS
        SELECT sha256(email) AS person, * EXCLUDE (customer_id, full_name, email, phone)
        FROM customers""")
    con.execute("""
        CREATE TABLE share.orders AS
        SELECT sha256(email) AS person, o.* EXCLUDE (order_id, customer_id)
        FROM orders o LEFT JOIN customers c USING (customer_id)""")
    con.execute("""
        CREATE TABLE share.web_events AS
        SELECT sha256(email) AS person, event_at, page_url AS page
        FROM web_events e LEFT JOIN customers c USING (customer_id)""")
    con.execute(r"""
        CREATE TABLE share.tickets AS
        SELECT sha256(email) AS person, opened_on, topic, regexp_replace(body, '\S+@\S+', '[email]', 'g') AS body
        FROM tickets t LEFT JOIN customers c USING (customer_id)""")


def support(con, region: str):
    """For the support team of one region: real contact details, but only for the customers of that region."""
    con.execute("CREATE TABLE share.customers AS SELECT * FROM customers WHERE region = ?", [region])
    con.execute("CREATE TABLE share.orders AS SELECT * EXCLUDE (order_id) FROM orders")
    con.execute("CREATE TABLE share.tickets AS SELECT * FROM tickets")


def partner(con):
    """For an advertising partner outside the company: totals per region and birth decade."""
    con.execute("""
        CREATE TABLE share.segments AS
        SELECT region, birth_year // 10 * 10 AS birth_decade,
               count(DISTINCT customer_id) AS customers, sum(amount_cents)::BIGINT AS revenue_cents
        FROM orders JOIN customers USING (customer_id)
        GROUP BY ALL""")


def erase(con, customer_id: int):
    """A customer has asked us to delete their data."""
    email = con.execute("SELECT email FROM customers WHERE customer_id = ?", [customer_id]).fetchone()[0]
    con.execute("DELETE FROM customers WHERE customer_id = ?", [customer_id])
    con.execute("INSERT INTO erasure_log VALUES (?, now() AT TIME ZONE 'UTC', ?)", [customer_id, f"deleted {email}"])


def after_restore(con):
    """The operator runs this after a backup was restored, before anything is shared. The backup can be older than an erasure."""
