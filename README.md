# Database MCP Server

A production-ready **FastMCP** server that gives AI agents structured, role-controlled access to multiple databases.

---

## Features

| | |
|---|---|
| **Multi-database** | SQLite, PostgreSQL, MySQL in one server |
| **Rich schema** | Table & column names, data types, nullability, PK flag, human-readable descriptions |
| **RBAC** | Per-role database + table access; wildcard `*` grants and `!table` denials |
| **Safe queries** | SELECT-only; SQL keyword blocklist; parameterised execution |
| **Agent identity** | Agents identify by `agent_id`; roles resolved from registry or runtime |
| **Admin tools** | `list_roles`, `register_agent` — admin-only at runtime |

---

## Quick Start

```bash
# 1. Install dependencies
pip install fastmcp
# pip install psycopg2-binary   # for PostgreSQL
# pip install mysql-connector-python  # for MySQL

# 2. Seed the demo SQLite database
python seed_demo_db.py

# 3. Start the server (stdio transport — for Claude Desktop / Claude Code)
python server.py

# 4. Or run with HTTP transport
fastmcp run server.py --transport streamable-http --port 8000
```

---

## Project Structure

```
db-mcp-server/
├── server.py                 # MCP tools (list_databases, get_schema, query, …)
├── seed_demo_db.py           # Populate the demo SQLite analytics DB
├── requirements.txt
│
├── config/
│   ├── databases.py          # ← ADD YOUR DATABASES HERE
│   └── roles.py              # ← DEFINE ROLES & AGENT MAP HERE
│
├── core/
│   ├── registry.py           # Multi-driver connection & schema introspection
│   └── access.py             # RBAC enforcement
│
├── databases/                # SQLite files live here
└── tests/
    └── test_server.py        # 26 pytest tests
```

---

## MCP Tools

### `list_databases`
Returns all databases the agent's role can access.

```json
[
  { "database": "analytics", "driver": "sqlite", "description": "Product analytics …" },
  { "database": "reporting",  "driver": "mysql",  "description": "Legacy reporting …" }
]
```

### `get_schema`
Returns schema for a database (or single table), filtered by role.

```json
{
  "events": [
    { "_table_description": "Raw product events (clicks, views, purchases)." },
    { "name": "event_id",   "data_type": "TEXT",    "nullable": false, "pk": true,
      "description": "Unique event identifier (UUID)." },
    { "name": "event_type", "data_type": "TEXT",    "nullable": true,  "pk": false,
      "description": "Enum: click | view | purchase | signup." }
  ]
}
```

### `query`
Execute a SELECT (parameterised, row-capped).

```json
{
  "columns":   ["event_type", "cnt"],
  "rows":      [["click", 142], ["view", 301]],
  "row_count": 2,
  "truncated": false
}
```

### `list_roles` *(admin)*
Returns the full role registry.

### `register_agent` *(admin)*
Assign a role to an agent at runtime (non-persistent).

---

## Adding a Database

Edit **`config/databases.py`**:

```python
"my_warehouse": {
    "driver":      "postgresql",          # sqlite | postgresql | mysql
    "connection": {
        "host":     os.environ.get("WH_HOST", "localhost"),
        "port":     5432,
        "database": "warehouse",
        "user":     "readonly",
        "password": os.environ.get("WH_PASSWORD", ""),
    },
    "description": "Data warehouse.",
    "tables": {
        "fact_sales": {
            "description": "Daily sales fact table.",
            "columns": {
                "sale_id":   "Primary key.",
                "amount":    "Sale amount in USD cents.",
            },
        },
    },
},
```

Then grant access in **`config/roles.py`**:

```python
"analyst": {
    "databases": {
        "my_warehouse": { "tables": ["fact_sales"] },
        …
    }
}
```

---

## Role System

```
readonly     – safe default, non-PII tables only
analyst      – analytics + reporting + orders/products (no PII)
pii_reader   – full read incl. PII tables
engineer     – all tables in all databases
admin        – engineer + admin tools
```

**Wildcard and deny syntax** (in `tables` list):

```python
"tables": ["*"]              # all tables
"tables": ["orders", "products"]  # explicit list
"tables": ["*", "!customers"]     # all except customers
```

**Agent → role mapping** in `config/roles.py → AGENT_ROLE_MAP`:

```python
AGENT_ROLE_MAP = {
    "my-agent-id": "analyst",
}
```

Or register at runtime via the `register_agent` tool (admin only).

---

## Claude Desktop Integration

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "database-server": {
      "command": "python",
      "args": ["/absolute/path/to/db-mcp-server/server.py"],
      "env": {
        "APP_DB_HOST":        "localhost",
        "APP_DB_PASSWORD":    "secret"
      }
    }
  }
}
```

---

## Security Notes

- **SELECT only** — INSERT/UPDATE/DELETE/DROP/etc. are blocked at the keyword level.
- **Parameterised queries** — SQL injection is prevented via driver-level placeholders.
- **Role enforcement** — every tool call verifies database + table access before touching the DB.
- **Least privilege** — create a dedicated `readonly` DB user at the database level too.
- **No credentials in code** — use environment variables (see `config/databases.py`).
