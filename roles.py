"""
Role & Agent Registry
======================
Define roles (permission sets) and map known agent IDs to those roles.

Role structure
--------------
Each role has:
  databases:
    "<db_name>":            # must match a key in DATABASE_REGISTRY
      tables: ["*"]         # "*" = all tables, or explicit list
                            # prefix with "!" to deny a specific table
  admin: true|false         # can call admin-only tools

Built-in roles
--------------
  readonly   – safe default; broad read access, no PII tables
  analyst    – analytics DB + reporting DB, no PII
  engineer   – all databases, all tables
  admin      – all + admin tools
  pii_reader – explicit access to PII tables (customers, users.email)
"""

ROLE_REGISTRY: dict = {

    # ------------------------------------------------------------------
    # readonly  –  default for unknown / unregistered agents
    # ------------------------------------------------------------------
    "readonly": {
        "description": "Safe default. Read access to non-PII tables.",
        "admin": False,
        "databases": {
            "analytics": {
                "tables": ["events", "sessions"],   # no 'users' (has email)
            },
            "reporting": {
                "tables": ["daily_sales", "kpi_snapshots"],
            },
            # no access to app_db
        },
    },

    # ------------------------------------------------------------------
    # analyst  –  data analysts querying aggregated / event data
    # ------------------------------------------------------------------
    "analyst": {
        "description": "Analytics & reporting read access, no PII.",
        "admin": False,
        "databases": {
            "analytics": {
                "tables": ["events", "sessions"],
            },
            "reporting": {
                "tables": ["daily_sales", "kpi_snapshots"],
            },
            "app_db": {
                "tables": ["orders", "products"],   # no customers
            },
        },
    },

    # ------------------------------------------------------------------
    # pii_reader  –  compliance / support teams who need PII
    # ------------------------------------------------------------------
    "pii_reader": {
        "description": "Full read access including PII tables.",
        "admin": False,
        "databases": {
            "analytics": {
                "tables": ["*"],          # all tables including users
            },
            "app_db": {
                "tables": ["*"],          # includes customers
            },
            "reporting": {
                "tables": ["*"],
            },
        },
    },

    # ------------------------------------------------------------------
    # engineer  –  internal engineering agents / debugging
    # ------------------------------------------------------------------
    "engineer": {
        "description": "Full read access to all databases and tables.",
        "admin": False,
        "databases": {
            "analytics":  {"tables": ["*"]},
            "app_db":     {"tables": ["*"]},
            "reporting":  {"tables": ["*"]},
        },
    },

    # ------------------------------------------------------------------
    # admin  –  administrative agents (manage roles, inspect config)
    # ------------------------------------------------------------------
    "admin": {
        "description": "Full access + admin tools (list_roles, register_agent).",
        "admin": True,
        "databases": {
            "analytics":  {"tables": ["*"]},
            "app_db":     {"tables": ["*"]},
            "reporting":  {"tables": ["*"]},
        },
    },
}


# ------------------------------------------------------------------
# Known agent → role mappings
# Add your agent IDs here, or register them at runtime via
# the `register_agent` MCP tool.
# ------------------------------------------------------------------
AGENT_ROLE_MAP: dict[str, str] = {
    # agent_id          role
    "agent-analytics-1":  "analyst",
    "agent-support-1":    "pii_reader",
    "agent-engineer-1":   "engineer",
    "agent-admin-1":      "admin",
    "ci-pipeline":        "readonly",
    # add more as needed…
}
