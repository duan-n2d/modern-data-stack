# Lab 2: count late events without losing them

**Where you are:** the operations team wants revenue per minute, live. Events reach you through two partitions and out of order.

**Why it matters:** a stream has no end, so the job must decide when a minute is complete. Decide too early and results are wrong. Decide too late and nobody sees them. Drop events silently and nobody knows.

## Start

```sh
python labs/lab.py start 2-late-events
python labs/lab.py check 2-late-events
```

Edit `labs/work/2-late-events/window.py`. No streaming engine is needed: `on_event` is called once per event, in arrival order.

## The rules

They are the rules Apache Flink uses for tumbling event-time windows, simplified:

1. Each partition has a highest event time seen so far.
2. The **watermark** is the *lowest* of those values over all active partitions, minus `bound`. It never moves back.
3. A partition is **idle**, and not part of rule 2, when more than `idle` seconds of arrival time have passed since its last event.
4. A window `[start, start + window)` is emitted, once, as soon as the watermark reaches its end.
5. An event is **late** when the watermark had already reached the end of its window before the event arrived. Late events go to `self.late`. They never vanish.

## Your task

The starter loses about one event in six. Find out which partition they come from, then follow the rules.

<details><summary>Hint 1: which events are lost?</summary>

Partition 1 is always about 45 seconds behind partition 0. What happens to the watermark when the fast partition sets it?
</details>

<details><summary>Hint 2: results stop after 900 seconds</summary>

While a partition sends nothing, its highest event time does not grow. Rule 3 is there for that. In the second test, partition 1 is silent for ten minutes and then sends its backlog.
</details>

## Done when

All seven checks pass. Then change `BOUND` in your head to 0 and to 600: what happens to late events, to the delay of results and to the number of open windows?

## In production

- **An idle partition is a common reason for a Flink job that runs without errors and emits nothing.** Set an idle timeout on the source: `withIdleness(...)` in the DataStream API or `table.exec.source.idle-timeout` in SQL.
- **Late events need an owner.** Send them to a side output or a table, count them, and alert on the rate. Correct the affected minutes with a batch job.
- **The bound is a business decision.** It trades delay for completeness. Measure the real delay distribution and choose a value you can defend.

Read more: [Flink: generating watermarks](https://nightlies.apache.org/flink/flink-docs-stable/docs/dev/datastream/event-time/generating_watermarks/)
