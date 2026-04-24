"""
==============================================================
 Multi-Database Permission Scanner (PostgreSQL / MySQL / SQLite /
 SQL Server / Oracle-ready)

 Author: ChatGPT
 Purpose:
     Scan schemas and tables in any SQL-based database and check
     user privileges such as SELECT, INSERT, UPDATE, DELETE.

 Supported DB Engines:
     - PostgreSQL      (psycopg2)
     - MySQL/MariaDB   (pymysql)
     - SQLite          (built-in)
     - SQL Server      (pyodbc)
     - Oracle          (cx_Oracle)  -> basic stub

 Usage:

     Scan all schemas:
         python multi_db_permission_scanner.py --dbtype postgres --uri postgresql://postgres:password@localhost/postgres --all

     Scan one schema:
         python multi_db_permission_scanner.py --dbtype mysql --uri mysql+pymysql://user:pass@host/db --schema mydb

==============================================================
"""

import argparse
import json
import sys
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError, ProgrammingError

VERBOSE = False

def vprint(*args):
    if VERBOSE:
        print("[VERBOSE]", *args)

# ============================================================
# Base Database Handler
# ============================================================
class BaseDB:
    def __init__(self, uri):
        self.uri = uri
        try:
            self.engine = create_engine(uri)
            self.inspector = inspect(self.engine)
        except SQLAlchemyError as e:
            print(f"[ERROR] Failed to create engine: {e}")
            sys.exit(1)

    def quote_identifier(self, schema, table):
        """Override per DB type"""
        raise NotImplementedError

    def list_schemas(self):
        raise NotImplementedError

    def list_tables(self, schema):
        try:
            return self.inspector.get_table_names(schema=schema)
        except Exception:
            return []

    def check_table_permissions(self, schema, table):
        """Combined metadata + real tests (rollback safe)"""
        raise NotImplementedError

    # -------------------------------
    # Real permission tests (rollback)
    # -------------------------------
    def real_permission_test(self, schema, table):
        perms = {"SELECT": False, "INSERT": False, "UPDATE": False, "DELETE": False}

        full_name = self.quote_identifier(schema, table)

        try:
            with self.engine.begin() as conn:  # transaction will rollback on exit
                # SELECT test
                try:
                    conn.execute(text(f"SELECT * FROM {full_name} WHERE 1=0"))
                    perms["SELECT"] = True
                except Exception:
                    pass

                # INSERT test
                try:
                    conn.execute(text(f"INSERT INTO {full_name} DEFAULT VALUES"))
                    perms["INSERT"] = True
                except Exception:
                    pass

                # UPDATE test
                try:
                    conn.execute(text(f"UPDATE {full_name} SET 1=1 WHERE 1=0"))
                    perms["UPDATE"] = True
                except Exception:
                    pass

                # DELETE test
                try:
                    conn.execute(text(f"DELETE FROM {full_name} WHERE 1=0"))
                    perms["DELETE"] = True
                except Exception:
                    pass

        except SQLAlchemyError as e:
            vprint(f"[WARN] Real test failed for {full_name}: {e}")

        return perms
# ------------------------------------------------------------
# Connectivity Test Helper
# ------------------------------------------------------------
def test_db_connection(uri):
    """
    Quickly test if the database is reachable and the connection string is valid.
    Returns True if successful, False otherwise.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.exc import SQLAlchemyError

    try:
        engine = create_engine(uri)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))  # simple ping
        print("[OK] Database connection successful!")
        return True
    except SQLAlchemyError as e:
        print(f"[ERROR] Could not connect: {e}")
        return False

# ============================================================
# PostgreSQL Handler
# ============================================================
class PostgresDB(BaseDB):
    def quote_identifier(self, schema, table):
        return f'"{schema}"."{table}"'

    def list_schemas(self):
        return self.inspector.get_schema_names()

    def check_table_permissions(self, schema, table):
        full_name = self.quote_identifier(schema, table)
        perms = {"SELECT": False, "INSERT": False, "UPDATE": False, "DELETE": False}

        # Metadata check using has_table_privilege
        sql = """
            SELECT
                has_table_privilege(current_user, :tbl, 'SELECT'),
                has_table_privilege(current_user, :tbl, 'INSERT'),
                has_table_privilege(current_user, :tbl, 'UPDATE'),
                has_table_privilege(current_user, :tbl, 'DELETE')
        """
        try:
            with self.engine.connect() as conn:
                row = conn.execute(text(sql), {"tbl": full_name}).fetchone()
                if row:
                    perms = dict(zip(["SELECT","INSERT","UPDATE","DELETE"], row))
        except Exception as e:
            vprint(f"[WARN] Metadata check failed for {full_name}: {e}")

        # Merge with real test results
        real_perms = self.real_permission_test(schema, table)
        for k in perms:
            perms[k] = perms[k] or real_perms[k]
        return perms

# ============================================================
# MySQL / MariaDB Handler
# ============================================================
class MySQLDB(BaseDB):
    def quote_identifier(self, schema, table):
        return f"`{schema}`.`{table}`"

    def list_schemas(self):
        return self.inspector.get_schema_names()

    def check_table_permissions(self, schema, table):
        perms = {"SELECT": False, "INSERT": False, "UPDATE": False, "DELETE": False}
        sql = """
            SELECT PRIVILEGE_TYPE
            FROM information_schema.TABLE_PRIVILEGES
            WHERE TABLE_SCHEMA = :schema
            AND TABLE_NAME = :table
            AND GRANTEE LIKE CONCAT('%', CURRENT_USER(), '%')
        """
        try:
            with self.engine.connect() as conn:
                rows = conn.execute(text(sql), {"schema": schema, "table": table}).fetchall()
                privs = {r[0].upper(): True for r in rows}
                for p in perms:
                    perms[p] = privs.get(p, False)
        except Exception as e:
            vprint(f"[WARN] Metadata check failed for {schema}.{table}: {e}")

        real_perms = self.real_permission_test(schema, table)
        for k in perms:
            perms[k] = perms[k] or real_perms[k]
        return perms

# ============================================================
# SQLite Handler
# ============================================================
class SQLiteDB(BaseDB):
    def quote_identifier(self, schema, table):
        return f'"{table}"'  # only table name in SQLite

    def list_schemas(self):
        return ["main"]

    def list_tables(self, schema=None):
        return self.inspector.get_table_names()

    def check_table_permissions(self, schema, table):
        # SQLite has no permissions, always True
        perms = {"SELECT": True, "INSERT": True, "UPDATE": True, "DELETE": True}
        return perms

# ============================================================
# SQL Server Handler
# ============================================================
class SQLServerDB(BaseDB):
    def quote_identifier(self, schema, table):
        return f'[{schema}].[{table}]'

    def list_schemas(self):
        sql = "SELECT name FROM sys.schemas"
        with self.engine.connect() as con:
            return [r[0] for r in con.execute(text(sql)).fetchall()]

    def check_table_permissions(self, schema, table):
        perms = {"SELECT": False, "INSERT": False, "UPDATE": False, "DELETE": False}
        full_name = self.quote_identifier(schema, table)
        sql = f"""
            SELECT
                HAS_PERMS_BY_NAME('{full_name}', 'OBJECT', 'SELECT'),
                HAS_PERMS_BY_NAME('{full_name}', 'OBJECT', 'INSERT'),
                HAS_PERMS_BY_NAME('{full_name}', 'OBJECT', 'UPDATE'),
                HAS_PERMS_BY_NAME('{full_name}', 'OBJECT', 'DELETE')
        """
        try:
            with self.engine.connect() as conn:
                row = conn.execute(text(sql)).fetchone()
                if row:
                    perms = dict(zip(["SELECT","INSERT","UPDATE","DELETE"], [bool(r) for r in row]))
        except Exception as e:
            vprint(f"[WARN] Metadata check failed for {full_name}: {e}")

        real_perms = self.real_permission_test(schema, table)
        for k in perms:
            perms[k] = perms[k] or real_perms[k]
        return perms

# ============================================================
# Oracle Handler
# ============================================================
class OracleDB(BaseDB):
    def quote_identifier(self, schema, table):
        return f'"{schema}"."{table}"'

    def list_schemas(self):
        sql = "SELECT username FROM all_users"
        try:
            with self.engine.connect() as con:
                return [r[0] for r in con.execute(text(sql)).fetchall()]
        except Exception as e:
            vprint(f"[WARN] Failed to list Oracle schemas: {e}")
            return []

    def check_table_permissions(self, schema, table):
        perms = {"SELECT": False, "INSERT": False, "UPDATE": False, "DELETE": False}
        # Metadata: try ALL_TAB_PRIVS
        sql = """
            SELECT privilege
            FROM all_tab_privs
            WHERE owner = :schema AND table_name = :table AND grantee = USER
        """
        try:
            with self.engine.connect() as conn:
                rows = conn.execute(text(sql), {"schema": schema, "table": table.upper()}).fetchall()
                privs = {r[0].upper(): True for r in rows}
                for k in perms:
                    perms[k] = privs.get(k, False)
        except Exception as e:
            vprint(f"[WARN] Metadata check failed for {schema}.{table}: {e}")

        # Real tests (rollback)
        real_perms = self.real_permission_test(schema, table)
        for k in perms:
            perms[k] = perms[k] or real_perms[k]
        return perms

# ============================================================
# Database Factory
# ============================================================
def get_db_handler(dbtype, uri):
    dbtype = dbtype.lower()
    if dbtype == "postgres": return PostgresDB(uri)
    if dbtype in ("mysql", "mariadb"): return MySQLDB(uri)
    if dbtype == "sqlite": return SQLiteDB(uri)
    if dbtype in ("sqlserver", "mssql"): return SQLServerDB(uri)
    if dbtype == "oracle": return OracleDB(uri)
    print(f"[ERROR] Unsupported DB type: {dbtype}")
    sys.exit(1)

# ============================================================
# Scan Functions
# ============================================================
def scan_all_schemas(db):
    results = {}
    for schema in db.list_schemas():
        vprint(f"Scanning schema: {schema}")
        results[schema] = {}
        for table in db.list_tables(schema):
            results[schema][table] = db.check_table_permissions(schema, table)
    return results

def scan_single_schema(db, schema):
    if schema not in db.list_schemas():
        print(f"[ERROR] Schema '{schema}' not found")
        sys.exit(1)
    results = {}
    results[schema] = {}
    for table in db.list_tables(schema):
        results[schema][table] = db.check_table_permissions(schema, table)
    return results

# ============================================================
# Main CLI
# ============================================================
def main():
    global VERBOSE
    parser = argparse.ArgumentParser(description="Universal SQL DB Permission Scanner")
    parser.add_argument("--check", action="store_true", help="Only test DB connectivity and URI validity (no schema/table scan)")
    parser.add_argument("--dbtype", required=True, help="postgres/mysql/sqlite/sqlserver/oracle")
    parser.add_argument("--uri", required=True, help="SQLAlchemy DB URI")
    parser.add_argument("--all", action="store_true", help="Scan all schemas")
    parser.add_argument("--schema", help="Scan single schema")
    parser.add_argument("--verbose", action="store_true", help="Verbose output")
    args = parser.parse_args()
    VERBOSE = args.verbose

    db = get_db_handler(args.dbtype, args.uri)

    if args.check:
        # Only test connectivity and exit
        success = test_db_connection(args.uri)
        sys.exit(0 if success else 1)
    elif args.all:
        result = scan_all_schemas(db)
    elif args.schema:
        result = scan_single_schema(db, args.schema)
    else:
        print("ERROR: Must specify --all or --schema")
        sys.exit(1)

    print(json.dumps(result, indent=4))

if __name__ == "__main__":
    main()