"""What leaves the warehouse, and for whom.

Every function gets `con`, a DuckDB connection to the warehouse. The first three write tables into `share`, an empty
database file that is attached to `con` and is then handed to one audience. That audience can read all of it.

Columns are always named, never `*`: a new column stays inside until someone decides who may see it.
"""
import hmac


def analytics(con, key: bytes):
    """For the data analysts: behaviour, but no identities. `key` is a secret that only this job knows."""
    # An HMAC of the customer id: the same in every table and every night, and nobody can repeat it without the key.
    ids = [i for (i,) in con.execute("SELECT customer_id FROM customers").fetchall()]
    con.execute("CREATE OR REPLACE TEMP TABLE pseudonym AS SELECT unnest(?::BIGINT[]) AS customer_id, unnest(?::VARCHAR[]) AS person",
                [ids, [hmac.digest(key, str(i).encode(), "sha256").hex() for i in ids]])
    # ORDER BY: in warehouse order, the position of a row would show who it is.
    con.execute("CREATE TABLE share.customers AS SELECT person, region FROM customers JOIN pseudonym USING (customer_id) ORDER BY ALL")
    # LEFT JOIN: orders of an erased customer have no person, but their money still counts.
    con.execute("CREATE TABLE share.orders AS SELECT person, order_date, amount_cents FROM orders LEFT JOIN pseudonym USING (customer_id) ORDER BY ALL")
    con.execute("""CREATE TABLE share.web_events AS SELECT person, event_at, split_part(page_url, '?', 1) AS page
                   FROM web_events LEFT JOIN pseudonym USING (customer_id) ORDER BY ALL""")
    con.execute("CREATE TABLE share.tickets AS SELECT person, opened_on, topic FROM tickets LEFT JOIN pseudonym USING (customer_id) ORDER BY ALL")


def support(con, region: str):
    """For the support team of one region: real contact details, but only for the customers of that region."""
    con.execute("CREATE TABLE share.customers AS SELECT customer_id, full_name, email, phone, region FROM customers WHERE region = ?", [region])
    # The rows of the other tables follow from the customers that were allowed.
    con.execute("""CREATE TABLE share.orders AS SELECT customer_id, order_date, amount_cents, delivery_note
                   FROM orders SEMI JOIN share.customers USING (customer_id)""")
    con.execute("CREATE TABLE share.tickets AS SELECT customer_id, opened_on, topic, body FROM tickets SEMI JOIN share.customers USING (customer_id)")


def partner(con):
    """For an advertising partner outside the company: totals per region and birth decade."""
    con.execute("""
        CREATE TABLE share.segments AS
        SELECT region, birth_year // 10 * 10 AS birth_decade,
               count(DISTINCT customer_id) AS customers, sum(amount_cents)::BIGINT AS revenue_cents
        FROM orders JOIN customers USING (customer_id)
        GROUP BY ALL
        HAVING count(DISTINCT customer_id) >= 10  -- people, not orders""")


def erase(con, customer_id: int):
    """A customer has asked us to delete their data."""
    person = con.execute("SELECT email, full_name, phone FROM customers WHERE customer_id = ?", [customer_id]).fetchone()
    cleaned = "by id: customers, orders, tickets, web_events"
    con.execute("BEGIN")
    if person:  # search by value too, while we still know the values: copies and free text have no customer_id
        email, name, phone = person
        digits = "".join(filter(str.isdigit, phone or ""))[-9:]
        con.execute("DELETE FROM campaign_may WHERE lower(email) = lower(?)", [email])
        for table, column in (("tickets", "body"), ("orders", "delivery_note")):
            con.execute(f"""UPDATE {table} SET {column} = '[removed]' WHERE contains(lower({column}), lower(?)) OR contains(lower({column}), lower(?))
                            OR contains(regexp_replace({column}, '[^0-9]', '', 'g'), ?)""", [email or None, name or None, digits or None])  # an empty text would match every row
        cleaned += "; by value: campaign_may, tickets, orders"
    con.execute("DELETE FROM tickets WHERE customer_id = ?", [customer_id])
    con.execute("DELETE FROM web_events WHERE customer_id = ?", [customer_id])
    con.execute("UPDATE orders SET customer_id = NULL, delivery_note = NULL WHERE customer_id = ?", [customer_id])  # the amounts stay for the books
    con.execute("DELETE FROM customers WHERE customer_id = ?", [customer_id])
    con.execute("INSERT INTO erasure_log VALUES (?, now() AT TIME ZONE 'UTC', ?)", [customer_id, cleaned])
    con.execute("COMMIT")


def after_restore(con):
    """The operator runs this after a backup was restored, before anything is shared. The backup can be older than an erasure."""
    for (customer_id,) in con.execute("SELECT DISTINCT customer_id FROM erasure_log").fetchall():
        erase(con, customer_id)
