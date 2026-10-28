from pc_price_pipeline.warehouse.schemas import DEFAULT_MERGE_KEYS, MERGE_KEYS


def build_merge_query(table: str, staging_table: str, columns: list[str], table_name: str) -> str:
    """
    Builds the MERGE statement that upserts a staging table into a star table.
    table and staging_table are fully qualified ids ("dataset.name"); table_name is the
    bare table name used to look up which columns identify a row (see MERGE_KEYS).
    """
    keys = MERGE_KEYS.get(table_name, DEFAULT_MERGE_KEYS)

    on_clause = " AND ".join(f"target.{key} = source.{key}" for key in keys)
    partition_clause = ", ".join(keys)

    update_clause = ", ".join(f"target.{col} = source.{col}" for col in columns)
    insert_cols = ", ".join(columns)
    insert_vals = ", ".join(f"source.{col}" for col in columns)
    # when a batch holds duplicates of the same row, keep the one with the most columns filled in
    order_clause = " + ".join(f"(CASE WHEN {col} IS NOT NULL THEN 1 ELSE 0 END)" for col in columns)

    return f"""
        MERGE `{table}` AS Target
        USING (
            SELECT * EXCEPT(dedup_rank) FROM (
                SELECT *, ROW_NUMBER() OVER (
                        PARTITION BY {partition_clause}
                        ORDER BY ({order_clause}) DESC
                ) AS dedup_rank
                FROM `{staging_table}`
            ) WHERE dedup_rank = 1
        ) AS Source
        ON {on_clause}
        WHEN MATCHED THEN UPDATE SET {update_clause}
        WHEN NOT MATCHED THEN INSERT ({insert_cols}) VALUES ({insert_vals});
    """
