def enforce_tls(uri: str, allow_insecure: bool) -> str:
    if allow_insecure:
        return uri

    if uri.startswith("postgresql://") and "sslmode=" not in uri:
        return uri + "?sslmode=verify-full"
    if uri.startswith("mysql://") and "ssl=" not in uri:
        return uri + "?ssl=true"
    if uri.startswith("mariadb://") and "ssl=" not in uri:
        return uri + "?ssl=true"

    # MSSQL/Oracle assumed preconfigured via DSN
    return uri
