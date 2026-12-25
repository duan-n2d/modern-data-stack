# Lab 5: read a tenth of the bytes

**Where you are:** 600,000 order events are stored as one Parquet file in random order. Two queries run all day: one customer's last week, and one day of revenue by country.

**Why it matters:** engines that charge by data scanned, and engines that charge by time, both get cheaper when a query can skip data. The file layout decides how much it can skip. No query rewrite can make up for a bad layout.

## Start

```sh
python labs/lab.py start 5-scan-cost
python labs/lab.py check 5-scan-cost
```

Edit `labs/work/5-scan-cost/layout.sql`. `{lake}` is replaced by the output folder.

The checks do not measure time, because that depends on your computer. They read the Parquet metadata and add up the compressed column chunks that a reader has to fetch: folders are skipped by partition value, row groups by their minimum and maximum.

## Your task

Both queries must read at most 10 percent of the bytes the starter layout needs. You may write at most 60 files.

<details><summary>Hint 1: nothing is skipped</summary>

In random order, every row group contains nearly every customer and every date, so its minimum and maximum say nothing.
</details>

<details><summary>Hint 2: one query is fast, the other is not</summary>

Which column do both queries filter on? Which one is left to sort by inside a file? How many customers does one row group cover?
</details>

## Try this too

- Partition by date *and* country. Why does it break the file limit and also make the first query worse?
- Write one file sorted by date and customer, without partitions. It passes with small row groups. When would you still want partitions?

## Done when

All four checks pass. Then price it: bytes saved per query, times queries per month, times what *your* platform charges per terabyte. Use your own bill, not a number from a blog.

## In production

- **Do not copy the small row groups.** They suit a dataset of a few megabytes. The DuckDB default is 122,880 rows, and files in a lake should usually be hundreds of megabytes, not kilobytes.
- **BigQuery** partitions and clusters, **Snowflake** prunes micro-partitions, **Iceberg and Delta** keep statistics per file. All of them reward the same thing: data that is filtered together is stored together.
- **Layout decays.** Streaming writes arrive in time order, not in customer order. Plan the job that sorts them again.

Read more: [DuckDB: Parquet tips](https://duckdb.org/docs/stable/data/parquet/tips), [Parquet file format](https://parquet.apache.org/docs/file-format/)
