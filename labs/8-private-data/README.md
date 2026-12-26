# Lab 8: share the data, not the people

**Where you are:** the revenue is right, so now everybody wants data. Three groups get a file from the warehouse every night: the analysts, the support team of each region, and an advertising partner outside the company. Somebody masked the email column, and the ticket says "GDPR: done". Today the first customer asks you to delete their data.

**Why it matters:** personal data rarely leaks through the column that everybody watches. It leaks through a web address, a delivery note, a hash that can be guessed, a table without a filter, or a backup.

## Start

```sh
python labs/lab.py start 8-private-data
cd labs/work/8-private-data
python publish.py            # writes the three files and prints the first rows of every table
python ../../lab.py check 8
```

Edit `share.py`. DuckDB has no users or roles, so access is decided by what is in the file: an audience can read all of its file and nothing else. That is a real boundary, and in a warehouse you would draw the same one with grants, masking and row policies. All people in this lab are invented. The checks work on their own copy of the warehouse.

| Warehouse table | Columns |
|---|---|
| `customers` | `customer_id`, `full_name`, `email`, `phone`, `region`, `birth_year` |
| `orders` | `order_id`, `customer_id`, `order_date`, `amount_cents`, `delivery_note` |
| `tickets` | `ticket_id`, `customer_id`, `opened_on`, `topic`, `body` |
| `web_events` | `event_id`, `customer_id`, `event_at`, `page_url` |
| `campaign_may` | `email`, `voucher`: a list that marketing uploaded by hand |
| `erasure_log` | `customer_id`, `erased_at`, `details`. It has its own backup, so a restore of the warehouse does not change it |

## Your task

1. `analytics`: the analysts follow customers through all tables, but must not learn who they are. Keep these tables and columns; you decide about all others:
   `customers` (`person`, `region`), `orders` (`person`, `order_date`, `amount_cents`), `web_events` (`person`, `event_at`, `page`) and `tickets` (`person`, `opened_on`, `topic`). `person` is a pseudonym: the same in every table and every night, and impossible to calculate without `key`.
2. `support`: a team sees names, contact details, orders and tickets, but only for the customers of its own region. Keep `customers` (`customer_id`, `full_name`, `email`, `phone`), `orders` (`customer_id`, `order_date`, `amount_cents`, `delivery_note`) and `tickets` (`customer_id`, `opened_on`, `topic`, `body`).
3. `partner`: show only groups with at least ten customers, with the columns of the starter. No totals: a total minus the groups that are shown gives a hidden group.
4. A column that somebody adds to the warehouse tomorrow must not appear in any file by itself.
5. `erase`: remove the person from the warehouse. The books must stay complete: order dates and amounts remain, without a link to the person, and revenue per day stays the same in the warehouse and in the analytics file. Other customers lose nothing: a ticket that mentions the person stays, without the person's data. The log must prove the erasure without naming the person; the customer id may stay there.
6. `after_restore`: a backup from before some erasures was restored. Make sure that everyone in the log is gone again. The log also names people who are not in this backup.

<details><summary>Hint 1: the analytics file still names people</summary>

Look at the columns that nobody thinks of as personal: `delivery_note`, `page_url` and the text of a ticket. A pattern for emails does not find a name, a phone number or `%40`. Do the analysts need the text at all?
</details>

<details><summary>Hint 2: the pseudonym</summary>

Everybody can hash a list of known emails and compare. A keyed hash (HMAC, in Python's `hmac` module) needs the secret. Calculate it in Python and join it as a small temporary table.
</details>

<details><summary>Hint 3: the person is still somewhere</summary>

Not every copy has a `customer_id`. One table knows only the email, written with different capital letters, and a neighbour mentions the person in tickets and in a delivery note. Look up the values before you delete them.
</details>

<details><summary>Hint 4: revenue changed after the erasure</summary>

Orders without a person are still orders. Which join in `analytics` drops them?
</details>

## Done when

All twelve checks pass. Then list the places in your own platform where one customer's email address is stored. Most teams find more than they expected.

## In production

- **For the company that holds the key, a pseudonym is still personal data.** Keep the key in a secret manager, away from the analysts, and protect the file too.
- **The key is not the only way back.** Someone who knows the date and amount of one order finds that customer's pseudonym, and all their other orders. Someone who also has the support file finds everybody. After the first erasure, all orders without a person belong to one customer. Rows in the order of the warehouse, or a rare mix of region and birth year, give people away as well. Share few columns, sort the rows, and never give both files to one reader.
- **Name the columns.** `SELECT *` and `EXCLUDE` publish everything that nobody thought of. A list of allowed columns fails in the safe direction. Classification tags do the same for many tables when the policy belongs to the table or the schema. When it belongs to single columns, a new column is open.
- **Small groups are only one risk.** Two files from two nights can differ by one person, and one big customer can dominate a large group. BigQuery and Snowflake can enforce a minimum group size in the query engine.
- **Free text is the hardest.** Tools that search for personal data find most of it, not all. Leave free text out unless somebody needs it.
- **An erasure does not end in the warehouse.** Files that were already sent, Kafka topics, old Iceberg snapshots (lab 4) and backups hold copies. The database file itself can keep deleted rows in free blocks: in DuckDB they are gone when you copy everything into a new file (`COPY FROM DATABASE`). Under the GDPR you must also tell the recipients, unless that is impossible or takes disproportionate effort.
- **Ask your lawyers which data must stay and for how long.** The GDPR has an exception for legal obligations such as bookkeeping. In Vietnam, Law 91/2025/QH15, in force since 1 January 2026, gives people the right to ask for deletion. This lab teaches the engineering and is not legal advice.

Read more: [GDPR Article 17, erasure](https://gdpr-info.eu/art-17-gdpr/), [GDPR Recital 26, pseudonyms](https://gdpr-info.eu/recitals/no-26/), [EDPB Guidelines 01/2025 on pseudonymisation](https://www.edpb.europa.eu/documents/guidelines/guidelines-012025-on-pseudonymisation_en), [Law 91/2025/QH15](https://phapluat.gov.vn/legal-documents/179252), [Snowflake: aggregation policies](https://docs.snowflake.com/en/user-guide/aggregation-policies), [BigQuery: analysis rules](https://docs.cloud.google.com/bigquery/docs/analysis-rules)
