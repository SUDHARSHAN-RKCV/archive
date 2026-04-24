from sqlalchemy import create_engine, text

# Replace with your real connection string
conn_str = "postgresql://sdnch:sdnch@scipher-ops-database.postgres.database.azure.com:5432/postgres?sslmode=require"

def main():
    try:
        engine = create_engine(conn_str, echo=True)

        with engine.connect() as conn:
            result = conn.execute(text("SELECT NOW()"))
            print("Connection successful!")
            print("Server time:", result.scalar())

    except Exception as e:
        print("Connection failed:")
        print(e)

if __name__ == "__main__":
    main()
