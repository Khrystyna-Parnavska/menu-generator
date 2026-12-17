import csv
from .db_connector import create_connection


class BaseModel:
    """Base model to provide database db."""

    def __init__(self, table_name: str):
        self.table_name = table_name
        self._columns = None

    @property
    def columns(self) -> list[str]:
        if self._columns is None:
            rows = self.run_query(
                """SELECT COLUMN_NAME AS Field
                   FROM information_schema.COLUMNS
                   WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s
                   ORDER BY ORDINAL_POSITION""",
                (self.table_name,),
            )
            if not rows:
                return []               # don't remember a failed lookup
            self._columns = [row['Field'] for row in rows]
        return self._columns

    def _add_params_for_query(self, params:dict):
        placeholders = ', '.join(['%s'] * len(params))
        values = tuple(params.values())
        return placeholders, values

    def _add_where_to_query(self, query, params:dict):
        """Append a WHERE clause built from {column: value} pairs (joined with AND)."""
        if not params:
            return query, ()
        unknown = set(params) - set(self.columns)
        if unknown:
            raise ValueError(f"Unknown column(s) for {self.table_name}: {unknown}")
        conditions = ' AND '.join(f'{column} = %s' for column in params)
        return f"{query} WHERE {conditions}", tuple(params.values())

    def fetch_column_names(self) -> list[str] | list[None] | None:
        """Fetch column names once and close connection immediately."""
        db = create_connection()
        if db:
            cursor = db.cursor(dictionary=True)
            try:
                # We use a direct cursor here to keep the logic contained
                cursor.execute(f"DESCRIBE {self.table_name}")
                results = cursor.fetchall()
                results = [row['Field'] for row in results]
                
            except Exception as ex:
                print(f"Error while fetching column names for {self.table_name}: {ex}")
                # Table might not exist yet during the very first run of setup_db.py
                results = []
            finally:
                cursor.close()
                db.close()
            self._columns = results
            return results
        
    def run_query(self, query, params:tuple = ())->list[dict] | list[None] | int:
        """
        Run a given SQL query with optional parameters.
        Args:
            query (str): The SQL query to execute.
            params (tuple, optional): Parameters for the SQL query. Defaults to None.
        Returns: The result of the query, if inserting, returns last inserted ID."""
        db = create_connection()
        if db:
            cursor = db.cursor(dictionary=True)
            try:
                cursor.execute(query, params or ())
                if query.strip().upper().startswith("SELECT"):
                    results = cursor.fetchall()
                else:
                    # COMMIT the changes so they are visible to other queries
                    db.commit()
                    # RETURN the last inserted ID for Foreign Key use
                    results = cursor.lastrowid # int
                return results
            except Exception as e:
                print(f"Query Error ({self.table_name}): {e}     with params: {params}")
                print(f"Query: {query}")
                return [None,]
            finally:
                cursor.close()
                db.close()
        else:
            print("No database available.")
            return [None,]
        
    def delete_all(self):
        """Delete all records from the table."""
        query = f"DELETE FROM {self.table_name}"
        return self.run_query(query)
    
    def delete(self, record_id):
        """Delete a record by its ID."""
        query = f"DELETE FROM {self.table_name} WHERE id = %s"
        return self.run_query(query, (record_id,))
    
    def insert(self, data: dict)-> int:
        """Insert a new record into the table."""
        columns = ', '.join(data.keys())
        placeholders, values = self._add_params_for_query(data)
        query = f"INSERT INTO {self.table_name} ({columns}) VALUES ({placeholders})"
        return self.run_query(query, values)
    
    def insert_many(self, data_list: list[dict], fast: bool = False)-> list[int]:
        """Insert multiple records into the table."""
        new_ids = []
        for data in data_list:
            if list(data.keys()) != self.columns[1:] and not fast:  # Exclude 'id'
                print(f"Error: Data keys {list(data.keys())} do not match model columns {self.columns[1:]}")
                return []
            else:
                columns = ', '.join(data_list[0].keys())
                placeholders = ', '.join(['%s'] * len(data_list[0]))
                query = f"INSERT INTO {self.table_name} ({columns}) VALUES ({placeholders})"
                values = tuple(data.values())
                new_id = self.run_query(query, values)
                new_ids.append(new_id)
        return new_ids
    
    def update(self, record_id, data: dict):
        """Update a record by its ID."""
        set_clause = ', '.join([f"{key} = %s" for key in data.keys()])
        values = tuple(data.values()) + (record_id,)
        query = f"UPDATE {self.table_name} SET {set_clause} WHERE id = %s"
        return self.run_query(query, values)

    def update_with_where(self, data: dict, where_params: dict|None = None, where_clause:str|None = None, where_values:tuple|None = None):
        """Update a record by its ID.
            where_clause must not contain where
        """
        set_clause = ', '.join([f"{key} = %s" for key in data.keys()])
        if where_params:
            where_clause, where_values = self.get_where_clause_from_dict(where_params)
            query = f"UPDATE {self.table_name} SET {set_clause} {where_clause}"
            where_values = tuple(where_values)
        elif not where_clause and not where_values:
            query = f"UPDATE {self.table_name} SET {set_clause}"
        else:
            query = f"UPDATE {self.table_name} SET {set_clause} WHERE {where_clause}"
        data_values = tuple(data.values())
        data_tuple = data_values + where_values if where_values else data_values
        return self.run_query(query, data_tuple)

    def update_many(self, params: list[tuple]):
        """Update multiple records."""
        conn = create_connection()
        cursor = conn.cursor()
        try:
            cursor.executemany(f"UPDATE {self.table_name} SET it = %s WHERE id = %s", params)
            conn.commit()
            print(f"Updated {cursor.rowcount} rows")
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def select_by_id(self, record_id):
        """Retrieve a record by its ID."""
        query = f"SELECT * FROM {self.table_name} WHERE id = %s"
        results = self.run_query(query, (record_id,))
        return results[0] if results else {}
    
    def select_all(self, where='', params=()):
        """Retrieve all records from the table."""
        query = f"SELECT * FROM {self.table_name} {where}"
        return self.run_query(query , params)
    
    def select_columns(self, cols:list, where_params:dict|None=None):
        existing_columns = self.fetch_column_names()
        table_name = self.table_name
        if not existing_columns:
            return None
        for col in cols:
            if col not in existing_columns:
                print(f"{col} does not exist in {table_name} table!")
                cols.remove(col)
        columns = ', '.join(cols)
        query = f"SELECT {columns} FROM {table_name}"
        if where_params:
            query, values = self._add_where_to_query(query, where_params)
            return self.run_query(query, tuple(values))
        else:
            return self.run_query(query)
        
    def get_where_clause_from_dict(self, conditions:dict)->tuple[str,list]:
        """Returns (where_clause, params)"""
        conditions_str = ' AND '.join([f"{key} = %s" for key in conditions.keys()])
        where_clause = 'WHERE ' + conditions_str
        values = conditions.values()
        return where_clause, values
    
    def filter_by(self, conditions:dict):
        """Retrieve records matching given conditions."""
        where_clause, values = self.get_where_clause_from_dict(conditions)
        query = f"SELECT * FROM {self.table_name} {where_clause}"
        return self.run_query(query, tuple(values))
    
    def populate_from_csv(self, file_path, delimiter=',', encoding='utf-8'):
        """
        Reads a CSV and inserts data based on the columns 
        defined in the child class (e.g., self.columns).
        """
        db = create_connection()
        if db:
            cursor = db.cursor()
            cursor.execute(f"DESCRIBE {self.table_name}")
            column_names = [col[0] for col in cursor.fetchall()]
            print(f"Table '{self.table_name}' columns: {column_names}")
        else:
            print("No database available.")

        try:
            print(f"Importing data from {file_path} into {self.table_name}...")
            with open(file_path, mode='r', encoding=encoding) as f:
                reader = csv.DictReader(f, delimiter=delimiter)
                # Clean headers to avoid hidden space issues
                csv_headers = [name.strip() for name in reader.fieldnames]
                reader.fieldnames = csv_headers

                # 1. FIND THE INTERSECTION
                # We only use columns that are both in your Model AND in the CSV
                # (Excluding 'id' because it's auto-increment)
                cols_to_use = [col for col in column_names if col in csv_headers and col != 'id']
                    
                if not cols_to_use:
                    print(f"❌ Error: No matching columns found between Model and CSV.")
                    return 

                # 2. DYNAMICALLY BUILD THE SQL
                columns_str = ", ".join(cols_to_use)
                placeholders = ", ".join(["%s"] * len(cols_to_use))
                sql = f"INSERT INTO {self.table_name} ({columns_str}) VALUES ({placeholders})"

                rows_to_insert = []
                for row in reader:
                    # --- PASTE THE FIX HERE ---
                    values = []
                    for col in cols_to_use:
                        val = row.get(col)
                        # val.strip() removes hidden spaces; 
                        # 'if val is not None' prevents crashing on empty cells
                        values.append(val.strip() if val is not None else None)
                    
                    rows_to_insert.append(tuple(values))
                if rows_to_insert:
                    cursor.executemany(sql, rows_to_insert)
                    db.commit()
                    print(f"✅ Successfully imported {len(rows_to_insert)} rows into {self.table_name}")
                    # print(f"Columns used: {cols_to_use}")

        except Exception as e:
            print(f"❌ CSV Import Error: {e}")
            db.rollback()
        finally:
            cursor.close()
            db.close()
if __name__ == "__main__":    # Example usage
    pass