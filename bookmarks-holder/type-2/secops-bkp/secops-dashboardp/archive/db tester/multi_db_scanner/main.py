import argparse
from security.secrets import load_secret
from security.tls import enforce_tls
from audit.audit_logger import init_audit_logger
from engines import postgres  # add other engines as needed

def get_engine(dbtype, uri):
    dbtype = dbtype.lower()
    if dbtype == "postgres":
        return postgres.PostgresDB(uri)
    # Add mysql, sqlite, mssql, oracle similarly
    raise RuntimeError(f"Unsupported DB type: {dbtype}")

def main():
    parser = argparse.ArgumentParser(description="Hardened DB Connectivity Checker")
    parser.add_argument("--dbtype", required=True, help="postgres/mysql/sqlite/mssql/oracle")
    parser.add_argument("--base-uri", required=True, help="DB URI without credentials")
    parser.add_argument("--user-secret", required=True, help="env/file/vault source for username")
    parser.add_argument("--pass-secret", required=True, help="env/file/vault source for password")
    parser.add_argument("--allow-insecure", action="store_true", help="Allow non-TLS")
    args = parser.parse_args()

    # Load secrets
    user = load_secret(args.user_secret)
    password = load_secret(args.pass_secret)

    # TLS enforcement
    uri = enforce_tls(args.base_uri, args.allow_insecure)

    # Secure URI build
    from sqlalchemy.engine.url import make_url
    url = make_url(uri)
    url = url.set(username=user, password=password)
    full_uri = str(url)

    # Audit log
    logger = init_audit_logger()
    logger.info(f"Scanner start | dbtype={args.dbtype}")

    # Engine
    engine = get_engine(args.dbtype, full_uri)

    # Connectivity test
    ok, msg = engine.test_connectivity()
    print(f"[+] Connectivity: {msg}")
    logger.info(f"Connectivity test result: {msg}")

if __name__ == "__main__":
    main()
