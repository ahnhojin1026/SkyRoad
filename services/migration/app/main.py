import os
from pathlib import Path

import psycopg


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://skyroad:skyroad@localhost:5432/skyroad",
)
MIGRATIONS_DIR = Path(os.getenv("MIGRATIONS_DIR", "/migrations"))


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"))


def ensure_history_table(connection: psycopg.Connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        cursor.execute("SELECT COUNT(*) FROM schema_migrations")
        history_count = cursor.fetchone()[0]
        cursor.execute("SELECT to_regclass('public.flight_operations')")
        canonical_schema_exists = cursor.fetchone()[0] is not None
        if history_count == 0 and canonical_schema_exists:
            cursor.executemany(
                "INSERT INTO schema_migrations (version, name) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                [
                    (path.name[:3], path.name)
                    for path in migration_files()
                    if path.name[:3] in {"001", "002", "003", "004", "005", "006", "007"}
                ],
            )


def run() -> None:
    files = migration_files()
    with psycopg.connect(DATABASE_URL) as connection:
        ensure_history_table(connection)
        for path in files:
            version = path.name[:3]
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM schema_migrations WHERE version = %s", (version,))
                if cursor.fetchone():
                    continue
                cursor.execute(path.read_text(encoding="utf-8"))
                cursor.execute(
                    """
                    INSERT INTO schema_migrations (version, name)
                    VALUES (%s, %s)
                    ON CONFLICT (version) DO NOTHING
                    """,
                    (version, path.name),
                )
                print(f"Applied migration {path.name}")
        connection.commit()


if __name__ == "__main__":
    run()
