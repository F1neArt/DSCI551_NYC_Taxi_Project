import mysql.connector
import pandas as pd
import time
import statistics
import re
from getpass import getpass

# Connect to the existing database.
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password=getpass("MySQL password: "),
    database="nyc_taxi",
    autocommit=True
)
cursor = conn.cursor()

month_params = ("2025-01-01", "2025-02-01")
day_params = ("2025-01-15", "2025-01-16")


def run_query(sql, params=None):
    cursor.execute(sql, params or ())
    return pd.DataFrame(cursor.fetchall(), columns=cursor.column_names)


def show(result):
    if result.empty:
        print("No matching records.")
    else:
        print(result.to_string(index=False))


# Display the SQL template and its bound parameters.
def print_sql(sql, params=None):
    print("\nSQL Statement:")
    print(sql.strip())
    if params is not None:
        print("\nParameters:", params)


# Representative SQL workload.
q1 = """
SELECT z.location_id, z.borough, z.zone_name, COUNT(*) AS trip_count
FROM Trip t JOIN TaxiZone z ON t.pickup_zone_id = z.location_id
WHERE t.pickup_datetime >= %s AND t.pickup_datetime < %s
GROUP BY z.location_id, z.borough, z.zone_name
ORDER BY trip_count DESC, z.location_id
LIMIT 10
"""

q5 = """
SELECT
    DATE(pickup_datetime) AS pickup_date,
    COUNT(*) AS trip_count,
    ROUND(AVG(fare_amount), 2) AS avg_fare
FROM Trip
WHERE pickup_datetime >= %s
    AND pickup_datetime < %s
GROUP BY DATE(pickup_datetime)
"""

q6 = """
SELECT
    trip_id,
    pickup_datetime,
    dropoff_datetime,
    pickup_zone_id,
    dropoff_zone_id,
    trip_distance,
    fare_amount
FROM Trip
WHERE pickup_zone_id = %s
    AND pickup_datetime >= %s
    AND pickup_datetime < %s
ORDER BY pickup_datetime, trip_id
LIMIT 100
"""


# Display the implemented schema, relationships, and database size.
def database_overview():
    print("\n===== Database Overview =====")
    print("\nTable row counts:")
    counts = []
    for table in ["Trip", "TaxiZone", "Vendor", "PaymentType", "RateCode"]:
        count = run_query(f"SELECT COUNT(*) AS row_count FROM `{table}`").iloc[0, 0]
        counts.append({"Table": table, "Rows": count})
    show(pd.DataFrame(counts))

    print("\nApproximate storage size (data and indexes, MiB):")
    show(run_query("""
        SELECT TABLE_NAME AS table_name,
               ROUND(DATA_LENGTH / 1048576, 2) AS data_mib,
               ROUND(INDEX_LENGTH / 1048576, 2) AS index_mib
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_NAME
    """))

    print("\nPrimary keys and foreign key relationships:")
    show(run_query("""
        SELECT TABLE_NAME AS table_name, COLUMN_NAME AS column_name,
               CONSTRAINT_NAME AS constraint_name,
               REFERENCED_TABLE_NAME AS references_table,
               REFERENCED_COLUMN_NAME AS references_column
        FROM information_schema.KEY_COLUMN_USAGE
        WHERE TABLE_SCHEMA = DATABASE()
          AND (CONSTRAINT_NAME = 'PRIMARY'
               OR REFERENCED_TABLE_NAME IS NOT NULL)
        ORDER BY TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION
    """))

    print("\nTrip schema:")
    show(run_query("SHOW COLUMNS FROM Trip")[["Field", "Type", "Null", "Key"]])

    print("\nSample trip records:")
    show(run_query("""
        SELECT trip_id, pickup_datetime, pickup_zone_id,
               dropoff_zone_id, trip_distance, fare_amount
        FROM Trip ORDER BY trip_id LIMIT 5
    """))
    print("\nSample TaxiZone records:")
    show(run_query("SELECT * FROM TaxiZone ORDER BY location_id LIMIT 5"))


# Print the actual execution plan instead of a truncated DataFrame.
def explain_analyze(sql, params):
    plan = run_query("EXPLAIN ANALYZE " + sql, params).iloc[0, 0]
    print(plan)
    return plan


# Inspect the current Q5 plan using the same date range as the experiment.
def query_processing():
    print("\n===== Query Processing: Q5 (January 15) =====")
    print_sql(q5, day_params)
    print("\nQuery result:")
    show(run_query(q5, day_params))
    print("\nEXPLAIN ANALYZE (current physical design):")
    plan = explain_analyze(q5, day_params)
    print("\nPlan analysis:")
    if "Index range scan" in plan:
        print("- Index range scan: MySQL accesses the requested date range.")
    elif "Table scan on Trip" in plan:
        print("- Full table scan: MySQL reads Trip and filters by date.")
    else:
        print("- Inspect the access operator in the plan above.")
    if "Multi-Range Read" in plan:
        print("- Multi-Range Read: batches row lookups to improve access locality.")
    if "Aggregate using temporary table" in plan:
        print("- Temporary table: computes the grouped COUNT and AVG.")
    print("- Read actual time, rows, and loops from the plan above.")


# Measure query execution plus result retrieval, excluding index creation.
def benchmark_query(sql, params, repeats=5):
    runtimes = []
    for i in range(repeats):
        start = time.perf_counter()
        cursor.execute(sql, params)
        cursor.fetchall()
        elapsed = (time.perf_counter() - start) * 1000
        runtimes.append(elapsed)
        print(f"Run {i + 1}: {elapsed:.2f} ms")
    return runtimes


# The first actual-time range belongs to the root operator.
def plan_time(plan):
    match = re.search(r"actual time=\S+?\.\.(\S+)", plan)
    return float(match.group(1)) if match else float("nan")


def index_exists():
    indexes = run_query("SHOW INDEX FROM Trip")
    return "idx_pickup_datetime" in indexes["Key_name"].values


def create_experiment_index():
    print("Creating idx_pickup_datetime...", flush=True)
    sql = "CREATE INDEX idx_pickup_datetime ON Trip(pickup_datetime)"
    print_sql(sql)
    cursor.execute(sql)
    print("Index created.")


# Reproduce the original Q5 before/after physical-design experiment.
def index_experiment():
    print("\n===== Physical Design: Q5 (January 15) =====")
    print_sql(q5, day_params)
    print("\nThis experiment drops and recreates only idx_pickup_datetime.")
    try:
        if index_exists():
            sql = "DROP INDEX idx_pickup_datetime ON Trip"
            print_sql(sql)
            cursor.execute(sql)
            print("Existing experimental index removed.")

        print("\n1. Before index: existing indexes")
        show(run_query("SHOW INDEX FROM Trip")[["Key_name", "Column_name", "Index_type"]])
        print("\nEXPLAIN ANALYZE (before):")
        before_plan = explain_analyze(q5, day_params)
        before_result = run_query(q5, day_params)
        print("\nBenchmark before index:")
        before_times = benchmark_query(q5, day_params)

        print("\n2. Create the index")
        create_experiment_index()
        show(run_query("SHOW INDEX FROM Trip")[["Key_name", "Column_name", "Index_type"]])
        print("\nEXPLAIN ANALYZE (after):")
        after_plan = explain_analyze(q5, day_params)
        after_result = run_query(q5, day_params)
        print("\nBenchmark after index:")
        after_times = benchmark_query(q5, day_params)

        print("\n3. Performance comparison")
        results = pd.DataFrame({
            "Metric": ["Mean runtime (ms)", "Median runtime (ms)", "EXPLAIN ANALYZE (ms)"],
            "Before": [statistics.mean(before_times), statistics.median(before_times), plan_time(before_plan)],
            "After": [statistics.mean(after_times), statistics.median(after_times), plan_time(after_plan)]
        })
        results["Speedup (x)"] = results["Before"] / results["After"]
        results["Reduction (%)"] = (1 - results["After"] / results["Before"]) * 100
        show(results.round(2))
        print("\nQuery result after indexing:")
        show(after_result)
        print("Same query result before and after:", before_result.equals(after_result))
        print("\nAccess method comparison:")
        for label, plan in [("Before", before_plan), ("After", after_plan)]:
            if "Index range scan" in plan:
                access = "Index range scan"
                if "Multi-Range Read" in plan:
                    access += " (Multi-Range Read)"
            elif "Table scan on Trip" in plan:
                access = "Full table scan on Trip"
            else:
                access = "See actual plan above"
            print(f"{label}: {access}")
        print("Compare actual rows and aggregation in both plans.")
        print("Benchmark times vary with caching and system conditions.")
    finally:
        # Restore the experiment index if the experiment stops early.
        if not index_exists():
            create_experiment_index()


# Interactive menu.
try:
    print("Connected to MySQL!")
    while True:
        print("\n========== NYC Taxi Database System ==========")
        print("DATABASE")
        print("1. Database Overview")
        print("\nQUERY WORKLOAD (January 2025)")
        print("2. Q1 - Top 10 Pickup Zones")
        print("3. Q5 - Daily Trip Demand")
        print("4. Q6 - Search Trips by Pickup Zone (January 15)")
        print("\nDATABASE PERFORMANCE")
        print("5. Q5 - Query Processing and Execution Plan (January 15)")
        print("6. Q5 - Physical Design and Index Experiment (rebuilds index)")
        print("0. Exit")

        choice = input("\nSelect an option: ").strip()
        if choice == "0":
            print("Application closed.")
            break

        try:
            if choice == "1":
                database_overview()
            elif choice == "2":
                print("\n===== Q1: Top 10 Pickup Zones =====")
                print_sql(q1, month_params)
                print("\nQuery Results:")
                show(run_query(q1, month_params))
            elif choice == "3":
                print("\n===== Q5: Daily Trip Demand =====")
                print_sql(q5, month_params)
                print("\nQuery Results (sorted by date in Python):")
                show(run_query(q5, month_params).sort_values("pickup_date"))
            elif choice == "4":
                print("\n===== Q6: Search Trips by Pickup Zone =====")
                print("\nZone selection: reuse Q1 and display its first five rows.")
                print_sql(q1, month_params)
                print("\nTop 5 Pickup Zones (January 2025):")
                top_zones = run_query(q1, month_params).head(5)
                show(top_zones)
                zone = int(input("\nSelect Pickup Zone ID (or another valid ID): ").strip())
                params = (zone, *day_params)
                print_sql(q6, params)
                result = run_query(q6, params)
                print(f"\nQuery Results: {len(result)} rows (maximum 100).")
                show(result)
            elif choice == "5":
                query_processing()
            elif choice == "6":
                index_experiment()
            else:
                print("Invalid option.")
        except ValueError:
            print("Invalid input. Please enter a numeric Zone ID.")
        except mysql.connector.Error as exc:
            print("Database query failed:", exc)
except (KeyboardInterrupt, EOFError):
    print("\nApplication closed.")
finally:
    cursor.close()
    conn.close()
