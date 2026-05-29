"""
Database MCP Server
===================
A FastMCP server that exposes multi-database access to AI agents with:
  - Schema introspection (table, column, type, description)
  - Role-based access control (RBAC) per database/table
  - Support for SQLite, PostgreSQL, and MySQL
  - Safe parameterised query execution
"""

import json
import os
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from config.databases import DATABASE_REGISTRY
from config.roles import ROLE_REGISTRY
from core.registry import DatabaseRegistry
from core.access import AccessController

# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="Database MCP Server",
    instructions=(
        "You have access to one or more databases. "
        "Always call `list_databases` first to see what is available, "
        "then `get_schema` to understand table structure before querying. "
        "Never ask the user for connection strings or credentials."
    ),
)

registry = DatabaseRegistry(DATABASE_REGISTRY)
access   = AccessController(ROLE_REGISTRY)


# ---------------------------------------------------------------------------
# Helper: resolve agent identity
# ---------------------------------------------------------------------------

def _resolve_agent(agent_id: str | None, role: str | None) -> tuple[str, str]:
    """Return (agent_id, resolved_role). Role from registry beats explicit arg."""
    agent_id = (agent_id or "anonymous").strip()
    resolved  = access.get_role(agent_id) or (role or "readonly").strip()
    return agent_id, resolved


# ---------------------------------------------------------------------------
# Tool: list_databases
# ---------------------------------------------------------------------------

@mcp.tool()
def list_databases(agent_id: str = "", role: str = "readonly") -> str:
    """
    List all databases the agent is permitted to access.

    Args:
        agent_id: Identifier of the calling agent (optional).
        role:     Fallback role if agent_id is not registered.

    Returns:
        JSON list of accessible database names and their drivers.
    """
    agent_id, resolved_role = _resolve_agent(agent_id, role)

    result = []
    for db_name, db_cfg in DATABASE_REGISTRY.items():
        if access.can_access_database(resolved_role, db_name):
            result.append({
                "database":    db_name,
                "driver":      db_cfg["driver"],
                "description": db_cfg.get("description", ""),
            })

    if not result:
        raise ToolError(f"Role '{resolved_role}' has no database access.")

    return json.dumps(result, indent=2)


# ---------------------------------------------------------------------------
# Tool: get_schema
# ---------------------------------------------------------------------------

@mcp.tool()
def get_schema(
    database: str,
    table: str = "",
    agent_id: str = "",
    role: str = "readonly",
) -> str:
    """
    Return schema details for a database (or single table).

    Each column entry includes: name, data_type, nullable, default, description.

    Args:
        database: Database name as returned by `list_databases`.
        table:    (optional) Return schema for this table only.
        agent_id: Identifier of the calling agent.
        role:     Fallback role.

    Returns:
        JSON dict mapping table names → column list.
    """
    agent_id, resolved_role = _resolve_agent(agent_id, role)

    if not access.can_access_database(resolved_role, database):
        raise ToolError(f"Role '{resolved_role}' cannot access database '{database}'.")

    conn = registry.get_connection(database)
    tables_meta = registry.get_schema(database)          # {table: [col_dicts]}

    # Filter to permitted tables
    allowed_tables = {
        t: cols for t, cols in tables_meta.items()
        if access.can_access_table(resolved_role, database, t)
    }

    if not allowed_tables:
        raise ToolError(
            f"Role '{resolved_role}' has no table access in database '{database}'."
        )

    if table:
        if table not in allowed_tables:
            raise ToolError(
                f"Table '{table}' not accessible for role '{resolved_role}' "
                f"in database '{database}'."
            )
        return json.dumps({table: allowed_tables[table]}, indent=2)

    return json.dumps(allowed_tables, indent=2)


# ---------------------------------------------------------------------------
# Tool: query
# ---------------------------------------------------------------------------

@mcp.tool()
def query(
    database: str,
    sql: str,
    params: list[Any] | None = None,
    agent_id: str = "",
    role: str = "readonly",
    max_rows: int = 500,
) -> str:
    """
    Execute a **read-only** SQL query and return results as JSON.

    Only SELECT statements are permitted. Table access is enforced via RBAC.

    Args:
        database: Target database name.
        sql:      SELECT statement with optional '?' / '%s' placeholders.
        params:   List of parameter values for placeholders.
        agent_id: Identifier of the calling agent.
        role:     Fallback role.
        max_rows: Maximum rows to return (capped at 1000).

    Returns:
        JSON with keys: columns, rows, row_count, truncated.
    """
    agent_id, resolved_role = _resolve_agent(agent_id, role)
    params = params or []
    max_rows = min(max_rows, 1000)

    # --- permission checks ---
    if not access.can_access_database(resolved_role, database):
        raise ToolError(f"Role '{resolved_role}' cannot access database '{database}'.")

    # Basic SQL safety: only SELECT
    normalised = sql.strip().upper()
    if not normalised.startswith("SELECT"):
        raise ToolError("Only SELECT statements are permitted.")

    for forbidden in ("INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER", "TRUNCATE", "EXEC"):
        if forbidden in normalised:
            raise ToolError(f"Statement contains forbidden keyword: {forbidden}")

    # Table-level access: extract referenced table names and verify
    referenced = _extract_table_names(sql)
    for t in referenced:
        if not access.can_access_table(resolved_role, database, t):
            raise ToolError(
                f"Role '{resolved_role}' cannot access table '{t}' "
                f"in database '{database}'."
            )

    # --- execute ---
    rows, columns = registry.execute_query(database, sql, params, max_rows + 1)

    truncated = len(rows) > max_rows
    if truncated:
        rows = rows[:max_rows]

    return json.dumps({
        "columns":   columns,
        "rows":      rows,
        "row_count": len(rows),
        "truncated": truncated,
    }, indent=2, default=str)


# ---------------------------------------------------------------------------
# Tool: list_roles (admin only)
# ---------------------------------------------------------------------------

@mcp.tool()
def list_roles(agent_id: str = "", role: str = "readonly") -> str:
    """
    List all registered roles and their permissions (admin-only).

    Args:
        agent_id: Identifier of the calling agent.
        role:     Fallback role.

    Returns:
        JSON description of every role.
    """
    agent_id, resolved_role = _resolve_agent(agent_id, role)

    if not access.is_admin(resolved_role):
        raise ToolError("Only admin agents can list roles.")

    return json.dumps(ROLE_REGISTRY, indent=2)


# ---------------------------------------------------------------------------
# Tool: register_agent (admin only)
# ---------------------------------------------------------------------------

@mcp.tool()
def register_agent(
    new_agent_id: str,
    new_role: str,
    agent_id: str = "",
    role: str = "readonly",
) -> str:
    """
    Assign a role to an agent at runtime (admin-only, non-persistent).

    Args:
        new_agent_id: Agent ID to register.
        new_role:     Role to assign.
        agent_id:     Calling agent's ID (must be admin).
        role:         Fallback role for calling agent.

    Returns:
        Confirmation message.
    """
    agent_id, resolved_role = _resolve_agent(agent_id, role)

    if not access.is_admin(resolved_role):
        raise ToolError("Only admin agents can register other agents.")

    if new_role not in ROLE_REGISTRY:
        raise ToolError(
            f"Unknown role '{new_role}'. Valid roles: {list(ROLE_REGISTRY.keys())}"
        )

    access.register_agent(new_agent_id, new_role)
    return json.dumps({"status": "ok", "agent_id": new_agent_id, "role": new_role})


# ---------------------------------------------------------------------------
# Utility: naive table-name extractor
# ---------------------------------------------------------------------------

def _extract_table_names(sql: str) -> list[str]:
    """
    Very lightweight extraction of table names from a SELECT statement.
    Catches FROM x, JOIN x, and comma-lists.  Good enough for RBAC; not a
    full SQL parser.
    """
    import re
    # Remove string literals to avoid false positives
    cleaned = re.sub(r"'[^']*'", "''", sql, flags=re.DOTALL)
    cleaned = re.sub(r'"[^"]*"', '""', cleaned, flags=re.DOTALL)

    tables: list[str] = []
    # FROM table1, table2  /  JOIN table  /  FROM (subq) AS alias  – skip subqueries
    patterns = [
        r"\bFROM\s+([\w,\s]+?)(?:\s+WHERE|\s+JOIN|\s+GROUP|\s+ORDER|\s+LIMIT|\s+HAVING|$)",
        r"\bJOIN\s+(\w+)",
    ]
    for pat in patterns:
        for m in re.finditer(pat, cleaned, re.IGNORECASE):
            for raw in m.group(1).split(","):
                name = raw.strip().split()[0]        # strip aliases
                if name and not name.startswith("("):
                    tables.append(name.lower())

    return list(set(tables))


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("Starting Database MCP Server…")
    registry.init_all()          # open / test all DB connections
    mcp.run()
