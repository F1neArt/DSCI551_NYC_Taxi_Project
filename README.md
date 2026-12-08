# DSCI 551 · NYC Taxi MySQL Project

This folder reorganizes **the uploaded `Tianlin_Yue_Final_Project(1).ipynb`**, preserving its original outputs in `archive/Tianlin_Yue_Final_Project_original.ipynb`. It does **not** include your raw Parquet/CSV or copy/modify the MySQL database on your Mac.

## What was verified in your original notebook

- `TaxiZone=265`, `Vendor=4`, `PaymentType=7`, `RateCode=7`.
- `Trip` had **3,475,226** rows after the full load; expected count matched.
- In-MySQL quality flags: invalid duration **2,051**, nonpositive distance **90,893**, negative fare-or-total **144,439**.
- Reference FK source values matched reference tables. All these are **records of what the old notebook displayed**, not a new execution of your local MySQL here.

## File layout

| File | Purpose | What happens on Run All? |
| --- | --- | --- |
| `01_data_exploration.ipynb` | Local Parquet/CSV and data quality analysis | Reads files, no database writes. |
| `02_database_setup.ipynb` | MySQL tables and 4 reference tables | `CREATE IF NOT EXISTS`, idempotent reference inserts. No changes to existing Trip rows. |
| `03_data_loading.ipynb` | ETL functions, test/full loads and validation | **Both inserts disabled by default**. Verifies existing data; can enable manually on an **empty** table. |
| `04_queries_and_indexing.ipynb` | SQL workload and index experiment scaffold | Reads MySQL. `EXPLAIN ANALYZE` and `CREATE INDEX` disabled by default. **Not yet benchmarked.** |
| `05_demo.ipynb` | Simple interactive Jupyter query UI | Reads MySQL only, after clicking Run Query. **Starter demo, not yet finalized.** |
| `archive/` | Unmodified original notebook | Retains all your completed historical code/outputs. |
| `data/` | Put raw downloaded files here | Raw files are **not** included in this package. |

## How to start on your Mac

1. Extract this folder and open **the folder itself** as your VS Code workspace.
2. Put your *existing* `yellow_tripdata_2025-01.parquet` and `taxi_zone_lookup.csv` into `data/`. No need to download again if you already have them.
3. Use the same Python environment as before; install missing packages with `%pip install -r requirements.txt` in a notebook (or `python -m pip install -r requirements.txt` in terminal).
4. Confirm MySQL Server is running locally. Your previous **committed** data remains in `nyc_taxi` in MySQL, independent of the notebooks.
5. **Continue with `04_queries_and_indexing.ipynb`.** Do not reload the 3.47M trips. `03_data_loading.ipynb` is provided for reproducibility and verification, not for mandatory re-execution.
6. Use `05_demo.ipynb` to test the live read-only UI.

## Safety notes

- **Don't rerun Full Import** on a nonempty `Trip` table. The newly generated `03_data_loading.ipynb` uses disabled-by-default flags and aborts if `Trip` already has rows.
- Your `trip_id BIGINT AUTO_INCREMENT` is a surrogate key, so MySQL would not inherently detect duplicate raw trips; the guard is intentional.
- The `CREATE TABLE IF NOT EXISTS` statements do not migrate/modify an already existing schema.
- The notebook asks for your MySQL password; the ZIP contains **no password**.
- `01_data_exploration.ipynb` repairs two notebook issues: original cells referenced `quality_df` and `chunk` without building them from scratch in the visible notebook.
- Index changes belong to the **later analysis experiment** and should only be done after recording a before-index baseline. Some indexes already exist automatically for PKs/FKs.

## Next course steps

Complete meaningful SQL queries → measure index/query-plan before/after → finish simple UI/demo → final report with actual `EXPLAIN ANALYZE` results and Google Drive share link.
