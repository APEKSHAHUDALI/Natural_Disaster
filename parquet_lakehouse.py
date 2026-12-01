import logging
import os
import sqlite3
import pyarrow as pa
import pyarrow.parquet as pq

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

class ParquetLakehouseExporter:
    """
    Exports normalized relational disaster data into a columnar Apache Parquet Lakehouse,
    partitioned by `disaster_type` and `year` with Snappy compression.
    Ready for distributed processing with Apache Spark, Polars, DuckDB, or Trino.
    """
    def __init__(self, db_path="database/natural_disasters_bda.db", output_root="lakehouse/gold"):
        self.db_path = db_path
        self.output_root = output_root

    def export_disaster_events(self):
        logging.info("Reading dim_disaster_core from SQLite for Parquet export...")
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM dim_disaster_core;")
        cols = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            logging.warning("No records found to export to Parquet.")
            return

        logging.info(f"Converting {len(rows)} rows to Apache Arrow Table...")
        # Construct Arrow table
        data_dict = {col: [row[i] for row in rows] for i, col in enumerate(cols)}
        table = pa.Table.from_pydict(data_dict)

        out_dir = os.path.join(self.output_root, "disaster_events")
        os.makedirs(out_dir, exist_ok=True)

        logging.info(f"Writing partitioned Parquet dataset to {out_dir} (partitioned by disaster_type, year)...")
        pq.write_to_dataset(
            table,
            root_path=out_dir,
            partition_cols=["disaster_type", "year"],
            compression="SNAPPY",
            use_dictionary=True
        )
        logging.info("Parquet Lakehouse export completed successfully.")

