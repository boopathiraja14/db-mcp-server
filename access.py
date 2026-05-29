"""
Access Controller
=================
Evaluates whether a role may access a given database or table.
Supports wildcard "*" grants and "!" prefix denials.
"""

from __future__ import annotations

from config.roles import AGENT_ROLE_MAP


class AccessController:
    def __init__(self, role_registry: dict) -> None:
        self._roles = role_registry
        # Runtime map (mutable, non-persistent)
        self._agent_map: dict[str, str] = dict(AGENT_ROLE_MAP)

    # ------------------------------------------------------------------
    # Agent ↔ role resolution
    # ------------------------------------------------------------------

    def get_role(self, agent_id: str) -> str | None:
        return self._agent_map.get(agent_id)

    def register_agent(self, agent_id: str, role: str) -> None:
        self._agent_map[agent_id] = role

    def is_admin(self, role: str) -> bool:
        return self._roles.get(role, {}).get("admin", False)

    # ------------------------------------------------------------------
    # Database-level access
    # ------------------------------------------------------------------

    def can_access_database(self, role: str, database: str) -> bool:
        role_cfg = self._roles.get(role)
        if not role_cfg:
            return False
        return database in role_cfg.get("databases", {})

    # ------------------------------------------------------------------
    # Table-level access
    # ------------------------------------------------------------------

    def can_access_table(self, role: str, database: str, table: str) -> bool:
        role_cfg = self._roles.get(role)
        if not role_cfg:
            return False

        db_perms = role_cfg.get("databases", {}).get(database)
        if not db_perms:
            return False

        allowed_tables: list[str] = db_perms.get("tables", [])

        # Collect explicit denials ("!tablename")
        denied  = {t[1:].lower() for t in allowed_tables if t.startswith("!")}
        granted = {t.lower()     for t in allowed_tables if not t.startswith("!")}

        t_lower = table.lower()

        if t_lower in denied:
            return False

        return "*" in granted or t_lower in granted

    # ------------------------------------------------------------------
    # Convenience: all allowed tables for (role, database)
    # ------------------------------------------------------------------

    def allowed_tables(self, role: str, database: str, all_tables: list[str]) -> list[str]:
        return [t for t in all_tables if self.can_access_table(role, database, t)]
