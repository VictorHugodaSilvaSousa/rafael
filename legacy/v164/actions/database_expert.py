from __future__ import annotations

import re
from typing import Any


def _normalize_sql(sql: str) -> str:
    return " ".join(str(sql or "").strip().split())


def _validate(sql: str) -> list[str]:
    s = _normalize_sql(sql).lower()
    issues = []
    if not s:
        return ["SQL vazio."]
    if "select *" in s:
        issues.append("Evite SELECT * em produção; escolha colunas explícitas.")
    if "delete from" in s and "where" not in s:
        issues.append("DELETE sem WHERE pode remover toda a tabela.")
    if "update " in s and "where" not in s:
        issues.append("UPDATE sem WHERE pode alterar toda a tabela.")
    if "drop table" in s or "truncate table" in s:
        issues.append("Operação destrutiva detectada; confirme o alvo e faça backup.")
    return issues


_DIALECT_NOTES = {
    "postgresql": "PostgreSQL: use EXPLAIN (ANALYZE, BUFFERS), índices B-tree/GIN/BRIN, JSONB, CTEs, window functions, VACUUM/ANALYZE e pg_stat_statements.",
    "mysql": "MySQL/MariaDB: use InnoDB, EXPLAIN ANALYZE (8.0+), índices compostos na ordem do filtro, utf8mb4 e INSERT ... ON DUPLICATE KEY UPDATE.",
    "sqlite": "SQLite: ative PRAGMA foreign_keys=ON e journal_mode=WAL, use EXPLAIN QUERY PLAN e transações em lote para escrita rápida.",
    "sqlserver": "SQL Server: use planos de execução reais, índices clustered/nonclustered com INCLUDE, MERGE com cuidado e TRY...CATCH em transações.",
    "oracle": "Oracle: use EXPLAIN PLAN/DBMS_XPLAN, sequências ou IDENTITY, bind variables e particionamento para tabelas grandes.",
    "mongodb": "MongoDB: modele pelo padrão de acesso (embed vs reference), crie índices compostos (regra ESR), use explain('executionStats') e aggregation pipeline.",
    "redis": "Redis: escolha a estrutura certa (string, hash, set, sorted set, stream), defina TTL, evite KEYS em produção (use SCAN).",
    "cassandra": "Cassandra: modele uma tabela por consulta, escolha bem partition key e clustering columns, evite ALLOW FILTERING.",
    "elasticsearch": "Elasticsearch: defina mappings explícitos, use filtros (cacheáveis) em vez de queries quando não precisar de score.",
    "neo4j": "Neo4j: use Cypher com MATCH por label indexado, constraints de unicidade e PROFILE para analisar consultas.",
}
_DIALECT_ALIASES = {"postgres": "postgresql", "pg": "postgresql", "sql": "postgresql", "mariadb": "mysql",
                    "mssql": "sqlserver", "sql server": "sqlserver", "mongo": "mongodb"}


def _template(kind: str, table: str = "tabela", dialect: str = "postgresql") -> str:
    k = kind.lower()
    if dialect == "mysql" and k in {"create_table", "upsert"}:
        if k == "create_table":
            return f"CREATE TABLE {table} (\n  id BIGINT AUTO_INCREMENT PRIMARY KEY,\n  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;"
        return f"INSERT INTO {table} (id, valor) VALUES (?, ?)\nON DUPLICATE KEY UPDATE valor = VALUES(valor);"
    if dialect == "sqlite" and k in {"create_table", "upsert"}:
        if k == "create_table":
            return f"CREATE TABLE {table} (\n  id INTEGER PRIMARY KEY,\n  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP\n);"
        return f"INSERT INTO {table} (id, valor) VALUES (?, ?)\nON CONFLICT(id) DO UPDATE SET valor = excluded.valor;"
    if k == "create_table":
        return f"CREATE TABLE {table} (\n  id BIGSERIAL PRIMARY KEY,\n  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()\n);"
    if k == "upsert":
        return f"INSERT INTO {table} (id, valor) VALUES ($1, $2)\nON CONFLICT (id) DO UPDATE SET valor = EXCLUDED.valor;"
    if k == "index":
        return f"CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_{table}_created_at ON {table}(created_at);"
    if k == "join":
        return "SELECT a.id, a.nome, b.valor\nFROM tabela_a a\nJOIN tabela_b b ON b.a_id = a.id;"
    return "SELECT column_name, data_type\nFROM information_schema.columns\nWHERE table_name = %s\nORDER BY ordinal_position;"


_SQLGLOT_DIALECTS = {"postgresql": "postgres", "sqlserver": "tsql"}  # demais nomes coincidem


def _sqlglot_name(dialect: str) -> str:
    d = _DIALECT_ALIASES.get(dialect, dialect)
    return _SQLGLOT_DIALECTS.get(d, d)


def _parse_check(sql: str, dialect: str) -> list[str]:
    """Real syntax check via sqlglot (github.com/tobymao/sqlglot); empty if OK or unavailable."""
    try:
        import sqlglot
        from sqlglot.errors import ParseError
    except ImportError:
        return []
    try:
        sqlglot.parse(sql, read=_sqlglot_name(dialect))
    except ParseError as exc:
        first = (exc.errors or [{}])[0]
        where = f" (linha {first.get('line')}, coluna {first.get('col')})" if first.get("line") else ""
        return [f"Erro de sintaxe{where}: {first.get('description') or exc}"]
    except Exception:
        return []  # dialeto que o sqlglot não conhece
    return []


def _transpile(sql: str, source: str, target: str, pretty: bool = True) -> str:
    import sqlglot

    return ";\n".join(sqlglot.transpile(sql, read=_sqlglot_name(source), write=_sqlglot_name(target), pretty=pretty))


def database_expert(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    params = dict(parameters or {})
    action = str(params.get("action", "explain")).lower().strip()
    topic = str(params.get("topic") or params.get("question") or "").strip()
    dialect = str(params.get("dialect", "postgresql")).lower().strip()
    dialect = _DIALECT_ALIASES.get(dialect, dialect)
    result = {"ok": True, "expertise": ["PostgreSQL", "MySQL/MariaDB", "SQLite", "SQL Server", "Oracle", "MongoDB",
                                        "Redis", "Cassandra", "Elasticsearch", "Neo4j", "modelagem", "normalização",
                                        "índices", "otimização", "transações", "pgAdmin", "Power BI"],
              "dialect": dialect}
    if dialect in _DIALECT_NOTES:
        result["dialect_notes"] = _DIALECT_NOTES[dialect]
    if action in {"validate", "review"}:
        result["issues"] = _parse_check(topic, dialect) + _validate(topic)
        result["sql"] = topic
    elif action in {"transpile", "convert", "format"}:
        target = str(params.get("target_dialect") or dialect).lower().strip()
        target = _DIALECT_ALIASES.get(target, target)
        try:
            result["sql"] = _transpile(topic, dialect, target)
            result["target_dialect"] = target
        except ImportError:
            return {"ok": False, "error": "sqlglot não está instalado. Execute: pip install sqlglot"}
        except Exception as exc:
            return {"ok": False, "error": f"Não consegui converter o SQL: {exc}"}
    elif action in {"generate", "sql"}:
        result["sql"] = _template(str(params.get("kind", "schema")), str(params.get("table", "tabela")), dialect)
    elif action == "explain":
        result["explanation"] = (
            "Para PostgreSQL, pense em esquema -> tabelas -> chaves -> índices -> consultas -> transações. "
            "No pgAdmin, a aba Query Tool é útil para executar e explicar consultas. "
            "No Power BI, prefira uma camada de dados limpa e medidas DAX separadas do modelo relacional."
        )
        result["recommended_topics"] = ["normalização", "JOINs", "CTEs", "window functions", "índices", "EXPLAIN ANALYZE", "views", "CTE", "transações", "backup/restore"]
    else:
        result["message"] = "Modo especialista disponível: explain, generate, validate ou transpile."
    if params.get("secret_admirer"):
        result["personal_note"] = "Recado especial: um admirador secreto está torcendo para você dominar bancos de dados."
    if player:
        try:
            player.write_log(f"[DB Expert] {action}")
        except Exception:
            pass
    return result
