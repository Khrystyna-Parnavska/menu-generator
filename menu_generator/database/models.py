import csv
from .db_connector import create_connection
from typing import Any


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

    def _extract_query_params(self, params: dict[str, Any]) -> tuple[str, tuple[Any, ...]]:
        """Generates SQL parameter placeholders and values from a dictionary.

        Creates a comma-separated string of ``%s`` placeholders matching the number
        of entries in ``params``, along with a tuple of the dictionary's values
        in the same order.

        Args:
            params: Dictionary mapping column names to the values to bind in the query.

        Returns:
            A tuple containing:
                - A string of comma-separated ``%s`` placeholders (e.g., ``"%s, %s, %s"``).
                - A tuple of the parameter values in matching order.
        """
        placeholders = ', '.join(['%s'] * len(params))
        values = tuple(params.values())
        return placeholders, values

    def _add_where_to_query(self,
                            query: str,
                            params: dict[str, Any]) -> tuple[str, tuple[Any, ...]]:
        """Appends a parameterized SQL WHERE clause to a query from column-value pairs.

        Validates that all keys in ``params`` exist in ``self.columns``, then joins
        each condition with ``AND`` using ``%s`` placeholders.

        Args:
            query: The base SQL query string to append the ``WHERE`` clause to.
            params: Dictionary mapping column names to the values to match.

        Returns:
            A tuple containing:
                - The SQL query string with the ``WHERE`` clause appended (or the
                original ``query`` if ``params`` is empty).
                - A tuple of the parameter values in matching order.

        Raises:
            ValueError: If any key in ``params`` is not present in ``self.columns``.
        """
        if not params:
            return query, ()
        unknown = set(params) - set(self.columns)
        if unknown:
            raise ValueError(f"Unknown column(s) for {self.table_name}: {unknown}")
        conditions = " AND ".join(f"{column} = %s" for column in params)
        return f"{query.rstrip()} WHERE {conditions}", tuple(params.values())

    def get_where_clause_from_dict(self, conditions: dict[str, Any], with_where_lit: bool = True,) -> tuple[str, tuple[Any, ...]]:
        """Builds a SQL WHERE clause and parameter values from a dictionary.

        Converts key-value pairs into ``column = %s`` conditions joined with ``AND``,
        optionally prefixed with ``WHERE``.

        Args:
            conditions: Dictionary mapping column names to the values to match.
            with_where_lit: Whether to prefix the returned clause with ``"WHERE "``.
                Defaults to ``True``.

        Returns:
            A tuple containing:
                - The formatted SQL condition string (empty string if ``conditions``
                is empty).
                - A tuple of the bound parameter values in matching order.
        """
        conditions_str = ' AND '.join([f"{key} = %s" for key in conditions.keys()])
        clause = ''
        if with_where_lit:
            clause += 'WHERE '
        clause += conditions_str
        values = conditions.values()
        return clause, tuple(values)

    def get_query_with_where_clause(self,
                                    query: str,
                                    where_params: dict[str, Any] | None = None,
                                    where_clause: str | None = None,
                                    where_values: tuple[Any, ...] | None = None,
                                    ) -> tuple[str, tuple[Any, ...]]:
        """Appends a SQL WHERE clause to a query from a dict, raw string, or both.

        Combines dictionary-based equality/filter parameters with a raw SQL condition
        string (useful for non-parameterized conditions like ``IS NULL`` or ``IS NOT NULL``).

        Args:
        query: The base SQL query string to append the ``WHERE`` clause to.
        where_params: Optional dictionary of column-value pairs to convert via
            ``get_where_clause_from_dict``.
        where_clause: Optional raw SQL condition string (without the leading ``WHERE``).
        where_values: Optional tuple of parameter values corresponding to placeholders
            in ``where_clause``.

        Returns:
            A tuple containing:
            - The full SQL query string with the ``WHERE`` clause appended (or the
            original ``query`` if no conditions were provided).
            - A tuple of all bound parameter values in order.

        Raises:
            ValueError: If ``where_values`` are provided without a ``where_clause``.
        """
        if where_values and not where_clause:
            raise ValueError("Missing 'where_clause' for the provided 'where_values'.")

        clauses: list[str,] = []
        values_final: list[Any,] = []

        if where_params:
            dict_clause, dict_values = self.get_where_clause_from_dict(where_params, with_where_lit=False)
            if dict_clause:
                clauses.append(dict_clause)
            if dict_values:
                values_final.extend(dict_values)

        if where_clause:
            clauses.append(where_clause)
        if where_values:
            values_final.extend(where_values)

        if not clauses:
            return query, ()

        query_final = f"{query.rstrip()} WHERE " + " AND ".join(clauses)
        return query_final, tuple(values_final)

    def fetch_column_names(self) -> list[str,] | list[None] | None:
        """Fetch table column names from db once and close connection immediately."""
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
        
    def run_query(self, query, params:tuple = ())->list[dict[str,Any],] | list[None] | int | None:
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
    
    def delete_id(self, record_id:int):
        """Delete a record by its ID.
        Args:
            record_id:int
        """
        query = f"DELETE FROM {self.table_name} WHERE id = %s"
        return self.run_query(query, (record_id,))

    def delete_with_where(self, where_params: dict[str,Any]|None = None, where_clause:str|None = None, where_values:tuple = ()):
        """Deletes rows from the table matching the given WHERE conditions.

        Constructs a ``DELETE FROM`` query using dictionary-based equality filters,
        a raw SQL condition string, or both, then executes it via ``run_query``.

        Args:
            where_params: Optional dictionary of column-value pairs to match.
            where_clause: Optional raw SQL condition string (without the leading ``WHERE``).
            where_values: Optional tuple of parameter values corresponding to placeholders
                in ``where_clause``.

        Returns:
            The result returned by ``self.run_query``.
        """
        query = f"DELETE FROM {self.table_name}"
        query_final, values_final = self.get_query_with_where_clause(query, where_params, where_clause, where_values)
        return self.run_query(query_final, values_final)
    
    def insert(self, data: dict[str, Any], fast:bool=True) -> int|None|list[None]:
        """Inserts a new record into the table.

        Args:
            data: Dictionary mapping column names to the values to insert.
            fast: If False, lets omit columns. Omitted columns fall back to their database defaults or ``NULL``, if allowed. 
                  Othervise raises ValueError
        Returns:
            The id of the inserted row returned by the database query.
        """
        if list(data.keys()) != self.columns[1:] and not fast: 
            raise ValueError(f"Data keys {list(data.keys())} do not match model columns {self.columns[1:]}")
            
        columns = ', '.join(data.keys())
        placeholders, values = self._extract_query_params(data)
        query = f"INSERT INTO {self.table_name} ({columns}) VALUES ({placeholders})"
        return self.run_query(query, values)
    
    def insert_many(self, data_list: list[dict[str, Any],], fast: bool = False)-> list[int,]:
        """Insert multiple records into the table.
        Args:
            data_list: List of dictionaries mapping column names to the values to insert.
            fast: If False, lets omit columns. Omitted columns fall back to their database defaults or ``NULL``, if allowed. 
                              Othervise raises ValueError
        Returns:
            The list of ids of the inserted rows returned by the database query.
        """
        new_ids = []
        for data in data_list:
            if list(data.keys()) != self.columns[1:] and not fast: 
                raise ValueError(f"Data keys {list(data.keys())} do not match model columns {self.columns[1:]}")
            else:
                columns = ', '.join(data_list[0].keys())
                placeholders = ', '.join(['%s'] * len(data_list[0]))
                query = f"INSERT INTO {self.table_name} ({columns}) VALUES ({placeholders})"
                values = tuple(data.values())
                new_id = self.run_query(query, values)
                new_ids.append(new_id)
        return new_ids
    
    def update(self, record_id:int, data: dict):
        """Update a record by its ID.
        Args: record_id:int
        Returns:
            The result returned by ``self.run_query``.
        """
        set_clause = ', '.join([f"{key} = %s" for key in data.keys()])
        values = tuple(data.values()) + (record_id,)
        query = f"UPDATE {self.table_name} SET {set_clause} WHERE id = %s"
        return self.run_query(query, values)

    def update_with_where(self, data: dict, where_params: dict|None = None, where_clause:str|None = None, where_values:tuple|None = ()):
        """Updates records matching the given WHERE conditions.

        Builds an ``UPDATE ... SET`` query from ``data`` and appends a ``WHERE``
        clause from dictionary-based equality filters, a raw SQL condition string,
        or both, then executes it via ``run_query``.

        Args:
            data: Dictionary mapping column names to their new values.
            where_params: Optional dictionary of column-value pairs to match.
            where_clause: Optional raw SQL condition string (must not contain a
                leading ``WHERE``).
            where_values: Optional tuple of parameter values corresponding to
                placeholders in ``where_clause``.

        Returns:
            The result returned by ``self.run_query``.

        Raises:
            ValueError: If ``data`` is empty, or if ``where_values`` are provided
                without a ``where_clause``.
        """
        set_clause = ', '.join([f"{key} = %s" for key in data.keys()])
        query = f"UPDATE {self.table_name} SET {set_clause}"

        query_final, values_final = self.get_query_with_where_clause(query, where_params, where_clause, where_values)

        data_values = tuple(data.values())
        data_tuple = data_values + values_final if values_final else data_values
        return self.run_query(query_final, data_tuple)

    def update_many_with_where(self, column:str, data: list[tuple[Any,Any]]):
        """Update multiple records by their id.
        Args:
            column: to update
            data: list of tuples containing values of the column to be updated and ids for where clause
        Returns:
            The result returned by ``self.run_query``.
        """
        conn = create_connection()
        cursor = conn.cursor()
        try:
            cursor.executemany(f"UPDATE {self.table_name} SET {column} = %s WHERE id = %s", data)
            conn.commit()
            print(f"Updated {cursor.rowcount} rows")
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
            conn.close()

    def select_by_id(self, record_id:int)->dict[str,Any]|None:
        """Retrieve a record by its ID."""
        query = f"SELECT * FROM {self.table_name} WHERE id = %s"
        results = self.run_query(query, (record_id,))
        return results[0] if results and isinstance(results, list) else None
    
    def select_all(self,)->list[dict[str,Any]]|list[None]:
        """Retrieve all records from the table."""
        query = f"SELECT * FROM {self.table_name}"
        return self.run_query(query)
    
    def select_columns_with_where(self, 
                       cols:list|None=None, 
                       where_params:dict|None=None, 
                       where_clause:str|None = None, 
                       where_values:tuple|None = ())->list[dict[str,Any]]|None:
        """Selects specified columns from the table matching the given WHERE conditions.

        Validates requested column names against the table's existing columns (allowing
        ``"*"`` as a wildcard), builds a ``SELECT`` query, and executes it via
        ``run_query``. If ``cols`` is empty or contains no valid column names, it
        defaults to ``["*"]``.

        Args:
            cols: Optional list of column names to retrieve. If omitted, empty, or
                if no provided column names exist in the table, defaults to ``["*"]``.
            where_params: Optional dictionary of column-value pairs to match.
            where_clause: Optional raw SQL condition string (must not contain a
                leading ``WHERE``).
            where_values: Optional tuple of parameter values corresponding to
                placeholders in ``where_clause``.

        Returns:
            A list of row dictionaries returned by ``self.run_query``, or ``None``
            if the table has no columns.
        """
        existing_columns = self.fetch_column_names()
        table_name = self.table_name
        if not existing_columns:
            return None
        valid_cols = []
        for col in cols:
            if col in existing_columns:
                valid_cols.append(col)
            else:
                print(f"{col} does not exist in {table_name} table!")
        if len(cols) == 0 or len(valid_cols) == 0:
            valid_cols = ['*',]
    
        columns = ', '.join(valid_cols)
        query = f"SELECT {columns} FROM {table_name}"
        final_query, final_values = self.get_query_with_where_clause(query, where_params, where_clause, where_values)
        return self.run_query(final_query, final_values)

    
    def filter_by(self, conditions:dict):
        """Retrieve records matching given conditions."""
        where_clause, values = self.get_where_clause_from_dict(conditions)
        query = f"SELECT * FROM {self.table_name} {where_clause}"
        return self.run_query(query, tuple(values))
    
    def populate_from_csv(self, file_path:str, delimiter:str=',', encoding:str='utf-8'):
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
