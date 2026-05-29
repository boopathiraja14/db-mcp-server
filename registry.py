"""
Database Registry
=================
Manages connections for SQLite, PostgreSQL, and MySQL.
Enriches introspected schema with the human-readable descriptions
defined in config/databases.py.
"""

from __future__ import annotations

import sqlite3
from typing import Any


class DatabaseRegistry:
    def __init__(self, config: dict) -> None:
        self._config = config
        self._connections: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Initialisation
    # ------------------------------------------------------------------

    def init_all(self) -> None:
        """Open (and test) every configured database connection."""
        for name, cfg in self._config.items():
            try:
                self._connect(name, cfg)
                print(f"  ✓  {name}  ({cfg['driver']})")
            except Exception as exc:
                print(f"  ✗  {name}  ({cfg['driver']}) — {exc}")

    def _connect(self, name: str, cfg: dict) -> Any:
        driver = cfg["driver"]
        conn_cfg = cfg["connection"]

        if driver == "sqlite":
            conn = sqlite3.connect(conn_cfg["database"], check_same_thread=False)
            conn.row_factory = sqlite3.Row

        elif driver == "postgresql":
            try:
                import psycopg2
                import psycopg2.extras
            except ImportError:
                raise ImportError("psycopg2 not installed. Run: pip install psycopg2-binary")
            conn = psycopg2.connect(**conn_cfg)
            conn.autocommit = True

        elif driver == "mysql":
            try:
                import mysql.connector
            except ImportError:
                raise ImportError("mysql-connector-python not installed. Run: pip install mysql-connector-python")
            conn = mysql.connector.connect(**conn_cfg)

        else:
            raise ValueError(f"Unsupported driver: {driver}")

        self._connections[name] = conn
        return conn

    # ------------------------------------------------------------------
    # Connection access
    # ------------------------------------------------------------------

    def get_connection(self, name: str) -> Any:
        if name not in self._config:
            raise KeyError(f"Unknown database: '{name}'")
        if name not in self._connections:
            self._connect(name, self._config[name])
        return self._connections[name]

    # ------------------------------------------------------------------
    # Schema introspection
    # ------------------------------------------------------------------

    def get_schema(self, db_name: str) -> dict[str, list[dict]]:
        """
        Return {table_name: [column_dict, …]} enriched with config descriptions.
        """
        cfg    = self._config[db_name]
        driver = cfg["driver"]
        meta   = cfg.get("tables", {})

        if driver == "sqlite":
            raw = self._schema_sqlite(db_name)
        elif driver == "postgresql":
            raw = self._schema_postgresql(db_name)
        elif driver == "mysql":
            raw = self._schema_mysql(db_name)
        else:
            raise ValueError(f"Unsupported driver: {driver}")

        # Enrich with descriptions from config
        enriched: dict[str, list[dict]] = {}
        for table_name, columns in raw.items():
            table_meta   = meta.get(table_name, {})
            col_meta     = table_meta.get("columns", {})
            enriched[table_name] = [
                {
                    **col,
                    "description": col_meta.get(col["name"], ""),
                }
                for col in columns
            ]
            # Inject table-level description as a synthetic first entry marker
            enriched[table_name].insert(0, {
                "_table_description": table_meta.get("description", ""),
            })

        return enriched

    # ── SQLite ──────────────────────────────────────────────────────────

    def _schema_sqlite(self, db_name: str) -> dict[str, list[dict]]:
        conn   = self.get_connection(db_name)
        cursor = conn.cursor()

        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [row[0] for row in cursor.fetchall()]

        schema: dict[str, list[dict]] = {}
        for table in tables:
            cursor.execute(f"PRAGMA table_info({table})")
            schema[table] = [
                {
                    "name":      row["name"],
                    "data_type": row["type"] or "TEXT",
                    "nullable":  not row["notnull"],
                    "default":   row["dflt_value"],
                    "pk":        bool(row["pk"]),
                }
                for row in cursor.fetchall()
            ]
        return schema

    # ── PostgreSQL ───────────────────────────────────────────────────────

    def _schema_postgresql(self, db_name: str) -> dict[str, list[dict]]:
        import psycopg2.extras
        conn   = self.get_connection(db_name)
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        cursor.execute("""
            SELECT table_name
            FROM   information_schema.tables
            WHERE  table_schema = 'public'
              AND  table_type   = 'BASE TABLE'
            ORDER  BY table_name
        """)
        tables = [row["table_name"] for row in cursor.fetchall()]

        schema: dict[str, list[dict]] = {}
        for table in tables:
            cursor.execute("""
                SELECT
                    column_name                         AS name,
                    data_type                           AS data_type,
                    is_nullable = 'YES'                 AS nullable,
                    column_default                      AS default,
                    (
                        SELECT COUNT(*)
                        FROM   information_schema.key_column_usage kcu
                        JOIN   information_schema.table_constraints tc
                               ON  tc.constraint_name = kcu.constraint_name
                               AND tc.table_schema    = kcu.table_schema
                        WHERE  kcu.table_name   = c.table_name
                          AND  kcu.column_name  = c.column_name
                          AND  tc.constraint_type = 'PRIMARY KEY'
                    ) > 0                               AS pk
                FROM   information_schema.columns c
                WHERE  table_name = %s
                  AND  table_schema = 'public'
                ORDER  BY ordinal_position
            """, (table,))
            schema[table] = [dict(row) for row in cursor.fetchall()]

        return schema

    # ── MySQL ────────────────────────────────────────────────────────────

    def _schema_mysql(self, db_name: str) -> dict[str, list[dict]]:
        conn   = self.get_connection(db_name)
        cursor = conn.cursor(dictionary=True)

        db_database = self._config[db_name]["connection"]["database"]
        cursor.execute("""
            SELECT table_name
            FROM   information_schema.tables
            WHERE  table_schema = %s
              AND  table_type   = 'BASE TABLE'
            ORDER  BY table_name
        """, (db_database,))
        tables = [row["TABLE_NAME"] for row in cursor.fetchall()]

        schema: dict[str, list[dict]] = {}
        for table in tables:
            cursor.execute("""
                SELECT
                    COLUMN_NAME                              AS name,
                    DATA_TYPE                                AS data_type,
                    IS_NULLABLE = 'YES'                      AS nullable,
                    COLUMN_DEFAULT                           AS `default`,
                    COLUMN_KEY = 'PRI'                       AS pk
                FROM   information_schema.columns
                WHERE  TABLE_SCHEMA = %s
                  AND  TABLE_NAME   = %s
                ORDER  BY ORDINAL_POSITION
            """, (db_database, table))
            schema[table] = [dict(row) for row in cursor.fetchall()]

        return schema

    # ------------------------------------------------------------------
    # Query execution
    # ------------------------------------------------------------------

    def execute_query(
        self,
        db_name: str,
        sql: str,
        params: list[Any],
        limit: int,
    ) -> tuple[list[list[Any]], list[str]]:
        """
        Execute a SELECT query and return (rows, column_names).
        Automatically adapts placeholder style per driver.
        """
        cfg    = self._config[db_name]
        driver = cfg["driver"]
        conn   = self.get_connection(db_name)

        # SQLite uses '?', Postgres/MySQL use '%s'
        if driver == "sqlite":
            sql = sql.replace("%s", "?")
        else:
            sql = sql.replace("?", "%s")

        if driver == "sqlite":
            cursor = conn.cursor()
            cursor.execute(sql, params)
            rows    = [list(row) for row in cursor.fetchmany(limit)]
            columns = [desc[0] for desc in cursor.description] if cursor.description else []

        elif driver == "postgresql":
            import psycopg2.extras
            cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cursor.execute(sql, params)
            raw     = cursor.fetchmany(limit)
            columns = list(raw[0].keys()) if raw else []
            rows    = [list(r.values()) for r in raw]

        elif driver == "mysql":
            cursor = conn.cursor(dictionary=True)
            cursor.execute(sql, params)
            raw     = cursor.fetchmany(limit)
            columns = list(raw[0].keys()) if raw else []
            rows    = [list(r.values()) for r in raw]

        else:
            raise ValueError(f"Unsupported driver: {driver}")

        return rows, columns
