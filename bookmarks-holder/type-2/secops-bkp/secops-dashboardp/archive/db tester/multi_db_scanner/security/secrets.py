import os

def load_secret(source: str) -> str:
    """
    Load secret from env, file, or vault.
    Examples:
        env:DB_USER
        file:/secure/path/user.enc
        vault:secret/db/username
    """
    if source.startswith("env:"):
        val = os.getenv(source[4:])
        if not val:
            raise RuntimeError(f"Missing secret in env: {source[4:]}")
        return val

    if source.startswith("file:"):
        path = source[5:]
        # Placeholder for actual decryption
        with open(path, "r") as f:
            return f.read().strip()

    if source.startswith("vault:"):
        # Implement your Vault integration here (AWS/HashiCorp/Azure)
        path = source[6:]
        # e.g., return vault_client.read_secret(path)
        raise NotImplementedError("Vault integration not implemented")

    raise RuntimeError(f"Unsupported secret source: {source}")
