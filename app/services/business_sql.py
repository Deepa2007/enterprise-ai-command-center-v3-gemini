"""Conservative read-only SQL gateway for a separately configured business database."""
import re
from sqlalchemy import create_engine, text
from app.config import settings

BLOCKED = re.compile(r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|merge|call|execute|copy|attach|detach|pragma|vacuum|into|outfile|load_file)\b", re.I)
TABLE = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][\w.]*)", re.I)

def run_readonly_query(sql: str, params: dict | None = None):
    if not settings.business_database_url:
        raise ValueError("BUSINESS_DATABASE_URL is not configured")
    normalized = sql.strip()
    if not normalized or len(normalized) > 10000 or ";" in normalized or "--" in normalized or "/*" in normalized:
        raise ValueError("Only one bounded SQL statement is allowed; comments and semicolons are rejected")
    if not re.match(r"^(select|with)\b", normalized, re.I) or BLOCKED.search(normalized):
        raise ValueError("Only read-only SELECT queries are allowed")
    allowed = {x.strip().lower() for x in settings.business_allowed_tables.split(",") if x.strip()}
    referenced = {x.lower() for x in TABLE.findall(normalized)}
    if not referenced or not allowed or not referenced.issubset(allowed):
        raise ValueError("Query references tables outside BUSINESS_ALLOWED_TABLES")
    engine = create_engine(settings.business_database_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            if conn.dialect.name == "postgresql":
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            elif conn.dialect.name == "sqlite":
                conn.exec_driver_sql("PRAGMA query_only=ON")
            result = conn.execute(text(normalized), params or {})
            rows = [dict(row._mapping) for row in result.fetchmany(settings.sql_max_rows + 1)]
            if len(rows) > settings.sql_max_rows:
                rows = rows[:settings.sql_max_rows]
            return {"columns": list(result.keys()), "rows": rows, "row_count": len(rows), "truncated_at": settings.sql_max_rows}
    finally:
        engine.dispose()
