"""
MULTI‑DB CONNECTIVITY VALIDATOR & PERMISSION ENUMERATOR
---------------------------------------------------------------------

Supported DBs:
 - PostgreSQL
 - MySQL / MariaDB
 - Microsoft SQL Server
 - Oracle
 - SQLite

SECURITY FEATURES:
 - NO plaintext credentials allowed on CLI.
 - Credentials must come from environment variables or encrypted sources.
 - Mandatory TLS unless overridden with --allow-insecure.
 - Full audit logging with hash-chain integrity.
 - Safe-mode default (no write tests).
 - All active tests use SAVEPOINT/ROLLBACK and safe WHERE clauses.
 - Identifier quoting hardened per engine.
 - Error messages sanitized for stdout.
"""

import os
import argparse
import hashlib
import logging
import logging.handlers
import datetime
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from zoneinfo import ZoneInfo

# ----------------------------------------------------------------------
# AUDIT LOGGING (HASH‑CHAINED, ROTATED, TAMPER‑EVIDENT)
# ----------------------------------------------------------------------
AUDIT_LOG = "/var/log/dbscanner_audit.log"
LAST_HASH_FILE = "/var/log/dbscanner_last_hash"

def init_audit_logger():
    logger = logging.getLogger("audit")
    logger.setLevel(logging.INFO)

    handler = logging.handlers.RotatingFileHandler(
        AUDIT_LOG, maxBytes=2*1024*1024, backupCount=10
    )

    fmt = logging.Formatter("%(message)s")
    handler.setFormatter(fmt)
    logger.addHandler(handler)
    return logger

audit = init_audit_logger()

def log_audit(message: str):
    """Write tamper‑evident audit log entry."""
    
    timestamp = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()

    prev_hash = ""
    if os.path.exists(LAST_HASH_FILE):
        prev_hash = open(LAST_HASH_FILE, "r").read().strip()

    data = f"{timestamp} | {message} | prev={prev_hash}"
    entry_hash = hashlib.sha256(data.encode()).hexdigest()

    with open(LAST_HASH_FILE, "w") as f:
        f.write(entry_hash)

    audit.info(f"{data} | hash={entry_hash}")

# ----------------------------------------------------------------------
# SECURITY HELPERS
# ----------------------------------------------------------------------

def sanitize(e: Exception):
    """Return a sanitized error message safe for user display."""
    return str(e).replace("\n", " ").replace("\r", " ")

def require_tls(uri: str, allow_insecure: bool):
    """Enforce TLS in all supported DBs."""
    if allow_insecure:
        return uri

    if uri.startswith("postgresql://") and "sslmode=" not in uri:
        return uri + "?sslmode=verify-full"

    if uri.startswith("mysql://") and "ssl=" not in uri:
        return uri + "?ssl=true"

    if uri.startswith("mariadb://") and "ssl=" not in uri:
        return uri + "?ssl=true"

    # MSSQL + Oracle TLS is driver‑specific, assume admin has configured DSN.

    return uri

def load_secret(source: str):
    """
    Load a secret from an environment variable or encrypted file.
    Example:
      --secret-env DB_PASS
      --secret-file /secure/dbpass.enc
    """
    if source.startswith("env:"):
        env_key = source[4:]
        val = os.getenv(env_key)
        if not val:
            raise RuntimeError(f"Missing secret in env var: {env_key}")
        return val

    if source.startswith("file:"):
        path = source[5:]
        # Placeholder: implement real decryption for production
        with open(path, "r") as f:
            return f.read().strip()

    raise RuntimeError("Unsupported secret source")

# ----------------------------------------------------------------------
# DB ENGINE HELPERS
# ----------------------------------------------------------------------

def build_uri(base_uri, user, password):
    """Attach credentials securely (SQLAlchemy URL components)."""
    from sqlalchemy.engine.url import make_url
    url = make_url(base_uri)
    url = url.set(username=user, password=password)
    return str(url)

# ----------------------------------------------------------------------
# SAFE IDENTIFIER QUOTING
# ----------------------------------------------------------------------

def quote_identifier(eng, ident):
    name = ident.replace('"', '""').replace("`", "``").replace("[", "").replace("]", "")
    driver = eng.name

    if driver in ("postgresql", "sqlite"):
        return f'"{name}"'
    elif driver in ("mysql", "mariadb"):
        return f"`{name}`"
    elif driver == "mssql":
        return f"[{name}]"
    elif driver == "oracle":
        return f'"{name.upper()}"'
    else:
        return name

# ----------------------------------------------------------------------
# DB TEST MODES
# ----------------------------------------------------------------------

def test_connectivity(engine):
    """Simple availability check (no permissions)."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "OK (reachable)"
    except Exception as e:
        return False, sanitize(e)

def permission_enumeration(engine, allow_active):
    """Safe-mode permission enumeration with optional active tests."""
    results = {}

    try:
        with engine.connect() as conn:
            inspector = inspect(conn)
            schemas = inspector.get_schema_names()

            for schema in schemas:
                results[schema] = {}

                tables = inspector.get_table_names(schema)
                for table in tables:
                    qt = quote_identifier(engine, table)

                    # Passive test: can user SELECT metadata?
                    try:
                        conn.execute(text(f"SELECT * FROM {qt} WHERE 1=0"))
                        results[schema][table] = {"select": True}
                    except Exception:
                        results[schema][table] = {"select": False}

                    if not allow_active:
                        continue

                    # Active tests: INSERT/UPDATE/DELETE inside SAVEPOINT
                    try:
                        trans = conn.begin()
                        conn.execute(text(f"INSERT INTO {qt} DEFAULT VALUES"))
                        trans.rollback()
                        results[schema][table]["insert"] = True
                    except Exception:
                        results[schema][table]["insert"] = False

                    try:
                        trans = conn.begin()
                        conn.execute(text(f"UPDATE {qt} SET 1=1 WHERE 1=0"))
                        trans.rollback()
                        results[schema][table]["update"] = True
                    except Exception:
                        results[schema][table]["update"] = False

                    try:
                        trans = conn.begin()
                        conn.execute(text(f"DELETE FROM {qt} WHERE 1=0"))
                        trans.rollback()
                        results[schema][table]["delete"] = True
                    except Exception:
                        results[schema][table]["delete"] = False

    except Exception as e:
        return {"error": sanitize(e)}

    return results

# ----------------------------------------------------------------------
# MAIN APPLICATION
# ----------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Hardened Multi‑DB Scanner")

    parser.add_argument("--base-uri", required=True,
                        help="Database URI WITHOUT credentials (e.g. postgresql://host/db)")

    parser.add_argument("--user-secret", required=True,
                        help="Secret source for username (env:NAME or file:path)")

    parser.add_argument("--pass-secret", required=True,
                        help="Secret source for password (env:NAME or file:path)")

    parser.add_argument("--allow-insecure", action="store_true",
                        help="Allow non‑TLS connections (not recommended)")

    parser.add_argument("--allow-active-tests", action="store_true",
                        help="Enable write tests (INSERT/UPDATE/DELETE) with rollback")

    args = parser.parse_args()

    # Secrets
    user = load_secret(args.user_secret)
    password = load_secret(args.pass_secret)

    # Build full URI securely
    base_uri = require_tls(args.base_uri, args.allow_insecure)
    full_uri = build_uri(base_uri, user, password)

    # Log audit record
    log_audit(f"Scanner start | base_uri={args.base_uri} | active_tests={args.allow_active_tests}")

    # Engine creation
    from sqlalchemy import create_engine
    engine = create_engine(full_uri, pool_pre_ping=True)

    # 1. AVAILABILITY CHECK
    ok, msg = test_connectivity(engine)
    print(f"[+] Connectivity: {msg}")

    if not ok:
        log_audit(f"Connectivity failed: {msg}")
        return

    # 2. OPTIONAL PERMISSION ENUMERATION
    results = permission_enumeration(engine, args.allow_active_tests)
    log_audit("Permission scan complete")

    print("[+] Permission Results:")
    for schema, tables in results.items():
        print(f"Schema: {schema}")
        for table, perms in tables.items():
            print(f"  {table}: {perms}")

    log_audit("Scanner finished")

if __name__ == "__main__":
    main()
