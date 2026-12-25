# Modern Data Engineering Deck

Live site: https://duan-n2d.github.io/modern-data-stack/

A free, bilingual (English and Vietnamese) learning deck on data engineering, from fundamentals to senior-level platform design. It has three parts that work together:

- **The deck:** 23 learning layers, deep dives into 15 technologies, end-to-end scenarios, incidents and a knowledge graph.
- **[Runnable labs](labs/README.md):** eight labs that follow one pipeline from CDC through dbt to a revenue incident and private data. They run on your computer with Python and check your answer. No Docker, no cloud account.
- **Knowledge checks:** short situations with an explanation for every answer. Answers and progress stay in your browser.

New here? Open [Learning paths by level](https://duan-n2d.github.io/modern-data-stack/#/intro/levels) and start with the level that matches your work.

## Build and preview

You need Node.js 20 or newer.

```sh
npm ci
npm run build                                       # writes dist/index.html
python -m http.server 8000 --directory dist         # then open http://localhost:8000/
```

The build puts everything into one HTML file and a copy at `dist/modern-data-stack-deck.html`, so older links keep working. `dist/` is not committed. GitHub Actions tests every pull request, and builds and deploys every push to `main`.

## Where things are

| Path | What it holds |
|---|---|
| `src/content/` | All slides, the curriculum, the learning paths and the knowledge graph, as YAML |
| `src/diagrams/` | Diagram functions that slides refer to by name |
| `src/engine/` | `core.js` renders slides, `intro.js` builds the opening slides, `app.js` handles navigation, search, progress and answers |
| `src/styles/`, `src/index.html` | Styling and the page shell |
| `scripts/` | Build, validation, link check and their tests |
| `labs/` | The hands-on labs |

Edit files under `src/` and rebuild. Never edit the generated HTML.

## Check your changes

```sh
npm run validate          # structure, both languages, links between slides, knowledge graph
npm test                  # validator, link checker and browser tests (needs Google Chrome)
npm run check-links       # external links
python labs/lab.py test   # needs: python -m pip install -r labs/requirements.txt
```

`npm run validate -- src/content/tech/006-kafka-continued.yaml` checks one file. It skips the checks that need the whole deck.

The link check fails for pages that are gone. A site that does not answer is only reported, because that says nothing about the link.

## Writing content

- Every text is a pair: `{en: ..., vi: ...}`. Terms that are the same in both languages can be a plain string.
- A slide's `id` is part of its address, for example `#/l03/comparison-matrix-choosing-a-platform`. Links, bookmarks and progress depend on it, so do not change or remove one. `scripts/fixtures/published-keys.txt` lists the published slides and a test protects them.
- When you verify a slide against the documentation, add the pages and the date. Readers see both.

  ```yaml
  refs:
    - [Airflow backfill, https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/backfill.html]
  checked: {on: "2026-12-25", applies: "Airflow 3.4"}
  ```

- A knowledge check is a slide with `k: quiz`. Each question has an `id`, `q`, `options`, `answer` (1 is the first option), `why`, and `slide`, the slide to review. Answers are saved by question `id`.
- Learning paths by level are under `tracks` in `src/content/curriculum.yaml`. Each step has a `slide` key and a `why` in both languages.
- The knowledge graph is in `src/content/graph.yaml`. A concept points at a slide and lists what it requires.

## Related projects

- [AI-Augmented Data Engineering Roadmap](https://github.com/duan-n2d/learning-data-platform): a 24-week, project-led plan. Use it when you want a schedule and longer project briefs.
- [learning-os](https://github.com/duan-n2d/learning-os): a personal study desk with spaced repetition and mock exams. Use it to remember what you learn here.
- [OpenLake Commerce Platform](https://github.com/duan-n2d/openlake-commerce-platform): a full streaming lakehouse in Docker. Use it after the labs, when you want to run the real systems.
