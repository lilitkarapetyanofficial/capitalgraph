# CapitalGraph — Wall Street Investment Intelligence

DS115 MiniDB | Lilit Karapetyan

## Project overview

CapitalGraph is an in-memory database for institutional holdings reported through SEC Form 13F. It contains 9,602,258 eligible holding records across three reporting quarters: December 2025, March 2026 and June 2026.

The application supports record management, indexed queries, financial analytics, graph exploration and historical stock-price visualization. Only one reporting quarter is fully indexed at a time.

I used AI tools mainly for Streamlit UI and UX development, identifying problems, suggesting solutions, reviewing code and improving specific parts of the project.

## How to run

Python 3.12 is recommended.

```bash
conda create -n capitalgraph python=3.12 -y
conda activate capitalgraph
python -m pip install -r requirements.txt
python -m streamlit run ui/app.py
```

Run these commands from the extracted CapitalGraph folder. If the environment already exists, skip its creation.

All prepared data are included. Record modifications are stored in memory and discarded when the quarter changes or the original quarter data are restored.

## Record schema

| Attribute    | Type               |
| ------------ | ------------------ |
| holding_id   | Numeric identifier |
| manager_cik  | Relational         |
| manager_name | Textual            |
| issuer_name  | Textual            |
| cusip        | Relational         |
| value_bucket | Categorical        |
| shares       | Numeric            |
| market_value | Numeric            |

The reporting period is partition metadata, not a record attribute.

| Category | Reported value in USD |
| -------- | --------------------- |
| Micro    | Below 100,000         |
| Small    | 100,000–999,999       |
| Medium   | 1,000,000–9,999,999   |
| Large    | 10,000,000–99,999,999 |
| Mega     | 100,000,000 and above |

The category is derived from `market_value` and stored using one-byte integer codes. Insertions and modifications automatically calculate the correct category.

## Data structures

**AVL trees**

Three compact AVL indexes support holding ID, market value and share quantity. Numerical keys include the holding ID to distinguish records with identical values. Subtree sizes support range counts and order statistics.

**Adjacency map**

The graph connects reporting managers with securities. Each undirected edge stores the number of corresponding holding lines and their combined reported value.

**Heap**

A bounded min-heap retrieves the largest K entity totals or shared-security counts without sorting every candidate.

## Features

- Search, insert, delete and modify holdings.
- Numerical range queries and categorical filtering.
- Minimum, maximum, mean, median and top-K analytics.
- BFS, DFS, shortest-hop paths and connected components.
- Ranking managers by shared securities.
- Quarterly comparisons and monthly stock-price charts.

Monthly stock prices are separate from reported institutional holding values.

## Complexity

Let n be the active record count, V the number of vertices, E the number of distinct edges and k the requested result count.

| Operation                        | Time                         |
| -------------------------------- | ---------------------------- |
| Database construction            | O(n log n)                   |
| Category derivation              | O(n)                         |
| Search and record updates        | O(log n)                     |
| Range or bucket count            | O(log n)                     |
| Range retrieval or bucket page   | O(log n + k)                 |
| All five bucket counts           | O(log n)                     |
| Minimum, maximum, median         | O(log n)                     |
| Mean                             | O(1)                         |
| Top-K holdings                   | O(k log n)                   |
| Top-K entities                   | O(E + V log(k + 1))          |
| Graph traversal and connectivity | O(V + E)                     |
| Shared-securities ranking        | Expected O(D + m log(k + 1)) |

D is the sum of the degrees of the selected manager's neighboring securities. m is the number of other managers reached.

The indexed database requires O(n + V + E) space. Each compact AVL node uses 29 bytes of array fields, excluding overhead. The categorical column adds one byte per original row.

## Data sources

- SEC Form 13F datasets:
  https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets

- SEC reporting instructions:
  https://www.sec.gov/files/form13f.pdf

- S&P 500 prices:
  https://dataset.aethereal.top/datasets/sp500-stock-prices

The SEC archives cover filing dates from September 2025 through August 2026. The prepared records exclude options, principal-amount positions and invalid or fractional quantities. Applicable amendments are incorporated.

The supplementary dataset contains 125,582 daily stock-price records. Monthly observations use the last available trading day's closing price.

Prepared data are included. Original SEC archives and stock-price source files are not included and can be obtained from the sources above. Source hashes and preparation details are recorded in `data/manifest.json`.

## Testing

```bash
python3 -m unittest discover -s tests -v
python3 benchmark.py --quarter 2026-06-30
```

The test suite contains 27 tests.

The saved June benchmark is in `tests/final_polish_benchmark.json`, which is also the source of the report's performance measurements.

Data verification results are in `tests/final_polish_data_audit.json`.

Running the benchmark generates a separate `tests/full_benchmark.json` output. Benchmark timings vary between computers and executions.

## Project structure

| Path             | Purpose                                   |
| ---------------- | ----------------------------------------- |
| core/            | Data structures, storage and queries      |
| data/            | Prepared datasets and preparation scripts |
| ui/              | Streamlit interface and charts            |
| tests/           | Unit tests and verification               |
| main.py          | Command-line entry point                  |
| benchmark.py     | Performance and correctness checks        |
| requirements.txt | Python dependencies                       |
| report.pdf       | Technical report                          |
