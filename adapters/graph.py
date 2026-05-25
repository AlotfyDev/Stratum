from __future__ import annotations

from typing import Any

import kuzu

from adapters.interfaces import GraphDBAdapter


def _fmt_value(v: Any) -> str:
    if isinstance(v, str):
        escaped = v.replace("'", "\\'")
        return f"'{escaped}'"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (list, tuple)):
        inner = ", ".join(_fmt_value(x) for x in v)
        return f"[{inner}]"
    if v is None:
        return "null"
    return f"'{str(v)}'"


def _dict_to_cypher(d: dict) -> str:
    parts = ", ".join(f"{k}: {_fmt_value(v)}" for k, v in d.items())
    return "{" + parts + "}"


class KuzuGraphAdapter(GraphDBAdapter):
    _rel_tables: dict[str, tuple[str, str]]
    """Kuzu (v0.11.3) embedded graph-database adapter with transaction support."""

    def __init__(self, database_path: str = ":memory:") -> None:
        self._db = kuzu.Database(database_path)
        self._conn = kuzu.Connection(self._db)
        self._rel_tables = {}
        self._in_transaction: bool = False

    def begin(self) -> None:
        self._conn.execute("BEGIN TRANSACTION")
        self._in_transaction = True

    def commit(self) -> None:
        self._conn.execute("COMMIT")
        self._in_transaction = False

    def rollback(self) -> None:
        self._conn.execute("ROLLBACK")
        self._in_transaction = False

    def __enter__(self):
        self.begin()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            try:
                self.rollback()
            except Exception:
                pass
        else:
            try:
                self.commit()
            except Exception:
                pass
        return False

    def create_node_table(self, name: str, schema: dict[str, str], pk: str, /) -> None:
        fields = ", ".join(f"{col} {typ}" for col, typ in schema.items())
        sql = f"CREATE NODE TABLE {name} ({fields}, PRIMARY KEY ({pk}))"
        self._conn.execute(sql)

    def create_rel_table(self, name: str, from_table: str, to_table: str, props: dict[str, str], /) -> None:
        if props:
            props_str = ", " + ", ".join(f"{col} {typ}" for col, typ in props.items())
        else:
            props_str = ""
        sql = f"CREATE REL TABLE {name} (FROM {from_table} TO {to_table}{props_str})"
        self._conn.execute(sql)
        self._rel_tables[name] = (from_table, to_table)

    def insert_node(self, table: str, props: dict, /) -> None:
        cypher_props = _dict_to_cypher(props)
        sql = f"CREATE (n:{table} {cypher_props})"
        self._conn.execute(sql)

    def update_node(self, table: str, id_val: Any, props: dict, /) -> None:
        set_str = ", ".join(f"n.{k} = ${k}" for k in props)
        params = {"id": id_val, **props}
        sql = f"MATCH (n:{table}) WHERE n.id = $id SET {set_str}"
        self._conn.execute(sql, params)

    def insert_rel(self, table: str, from_key: Any, to_key: Any, props: dict, /) -> None:
        from_tbl, to_tbl = self._rel_tables[table]
        cypher_props = _dict_to_cypher(props)
        sql = (
            f"MATCH (a:{from_tbl}), (b:{to_tbl}) "
            f"WHERE a.id = {_fmt_value(from_key)} AND b.id = {_fmt_value(to_key)} "
            f"CREATE (a)-[r:{table} {cypher_props}]->(b)"
        )
        self._conn.execute(sql)

    def execute(self, query: str, params: dict | None = None, /) -> list[dict]:
        result = self._conn.execute(query, params or {})
        columns = result.get_column_names()
        rows: list[dict] = []
        while result.has_next():
            rows.append(dict(zip(columns, result.get_next())))
        return rows

    def close(self) -> None:
        pass
