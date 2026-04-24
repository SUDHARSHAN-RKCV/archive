
"""
How to Run It
1. Full scan, normal output
    python db-test.py --uri "postgresql://postgres:password@localhost/postgres" --all
2. Full scan, verbose mode
    python db-test.py --uri "postgresql://postgres:password@localhost/postgres" --all --verbose
3. Single schema scan
    python db-test.py --uri "postgresql://postgres:password@localhost/postgres" --schema public
4. Single schema scan (verbose)
    python db-test.py --uri "postgresql://postgres:password@localhost/postgres" --schema "SEC-ops" --verbose

"""

import psycopg2
from psycopg2 import sql
import argparse
import sys


# Global flag
VERBOSE = False


def vprint(*args):
    """Print only if verbose mode is On."""
    if VERBOSE:
        print("[VERBOSE]", *args)


# ----------------------------------------------------
# DB CONNECT
# ----------------------------------------------------
def get_connection(uri):
    vprint("Attempting connection to:", uri)

    try:
        conn = psycopg2.connect(uri)
        conn.autocommit = True
        print("[OK] Connected to PostgreSQL")
        return conn

    except Exception as e:
        print(f"[ERROR] Could not connect: {e}")
        sys.exit(1)


def check_database_access(uri, verbose=False):
    """
    Tests:
    - DB is reachable
    - User authentication succeeds
    - User has CONNECT + CREATE privileges (optional but informative)
    """

    try:
        conn = psycopg2.connect(uri)
    except Exception as e:
        return {
            "status": "error",
            "reachable": False,
            "authenticated": False,
            "message": str(e)
        }

    dbname = conn.info.dbname
    user = conn.info.user

    if verbose:
        print(f"[VERBOSE] Connected to DB: {dbname} as user: {user}")

    # Test CONNECT and CREATE privilege on the database
    privilege_sql = """
        SELECT
            has_database_privilege(%s, %s, 'CONNECT'),
            has_database_privilege(%s, %s, 'CREATE');
    """

    with conn.cursor() as cur:
        cur.execute(privilege_sql, (user, dbname, user, dbname))
        can_connect, can_create = cur.fetchone()

    conn.close()

    return {
        "status": "ok",
        "reachable": True,
        "authenticated": True,
        "database": dbname,
        "user": user,
        "privileges": {
            "CONNECT": can_connect,
            "CREATE": can_create
        }
    }



# ----------------------------------------------------
# TEST PERMISSIONS FOR ONE TABLE
# ----------------------------------------------------
def check_permissions(conn, schema, table, verbose=False):
    """
    Check SELECT, INSERT, UPDATE, DELETE permissions for a table.
    Preserves case & special characters using quote_ident().
    """

    query = sql.SQL("""
        SELECT
            has_table_privilege({user},
                quote_ident({schema}) || '.' || quote_ident({table}),
                'SELECT'
            ),
            has_table_privilege({user},
                quote_ident({schema}) || '.' || quote_ident({table}),
                'INSERT'
            ),
            has_table_privilege({user},
                quote_ident({schema}) || '.' || quote_ident({table}),
                'UPDATE'
            ),
            has_table_privilege({user},
                quote_ident({schema}) || '.' || quote_ident({table}),
                'DELETE'
            );
    """).format(
        user=sql.Literal(conn.info.user),
        schema=sql.Literal(schema),
        table=sql.Literal(table)
    )

    if verbose:
        print("\n[VERBOSE] Executing SQL:")
        print(query.as_string(conn))

    with conn.cursor() as cur:
        cur.execute(query)
        select_p, insert_p, update_p, delete_p = cur.fetchone()

    return {
        "SELECT": select_p,
        "INSERT": insert_p,
        "UPDATE": update_p,
        "DELETE": delete_p,
    }



# ----------------------------------------------------
# LIST SCHEMAS
# ----------------------------------------------------
def list_schemas(conn):
    vprint("Fetching schema list")

    with conn.cursor() as cur:
        cur.execute("""
            SELECT schema_name
            FROM information_schema.schemata
            ORDER BY schema_name;
        """)
        result = [row[0] for row in cur.fetchall()]

    vprint("Schemas found:", result)
    return result


# ----------------------------------------------------
# LIST TABLES FOR A SCHEMA
# ----------------------------------------------------
def list_tables(conn, schema):
    vprint(f"Fetching tables for schema: {schema}")

    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = %s
            ORDER BY table_name;
        """, (schema,))
        result = [row[0] for row in cur.fetchall()]

    vprint(f"Tables found in {schema}:", result)
    return result


# ----------------------------------------------------
# SCAN ALL SCHEMAS
# ----------------------------------------------------
def scan_all_schemas(conn):
    all_results = {}
    schemas = list_schemas(conn)

    for schema in schemas:
        vprint(f"Scanning schema: {schema}")

        tables = list_tables(conn, schema)
        schema_data = {}

        for table in tables:
            schema_data[table] = check_permissions(conn, schema, table)

        all_results[schema] = schema_data

    return all_results


# ----------------------------------------------------
# SCAN ONLY ONE SCHEMA
# ----------------------------------------------------
def scan_single_schema(conn, schema):
    vprint(f"Validating schema exists: {schema}")

    with conn.cursor() as cur:
        cur.execute("""
            SELECT schema_name 
            FROM information_schema.schemata 
            WHERE schema_name = %s;
        """, (schema,))
        if not cur.fetchone():
            print(f"[ERROR] Schema '{schema}' does not exist.")
            sys.exit(1)

    tables = list_tables(conn, schema)

    result = {}
    for table in tables:
        result[table] = check_permissions(conn, schema, table)

    return {schema: result}


# ----------------------------------------------------
# MAIN EXECUTION
# ----------------------------------------------------
def main():

    global VERBOSE

    parser = argparse.ArgumentParser(
        description="PostgreSQL Schema/Table Permission Checker"
    )

    parser.add_argument("--uri", required=True, help="PostgreSQL connection URI")
    parser.add_argument("--all", action="store_true", help="Scan ALL schemas")
    parser.add_argument("--schema", help="Scan ONLY this schema")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose logging")

    args = parser.parse_args()

    VERBOSE = args.verbose

    # Connect
    conn = get_connection(args.uri)

    # Choose action
    if args.all:
        print("[+] Running full scan across ALL schemas...\n")
        result = scan_all_schemas(conn)

    elif args.schema:
        print(f"[+] Running scan for schema '{args.schema}'...\n")
        result = scan_single_schema(conn, args.schema)

    else:
        print("ERROR: You must use either --all OR --schema <name>")
        sys.exit(1)

    # Print as JSON
    import json
    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()