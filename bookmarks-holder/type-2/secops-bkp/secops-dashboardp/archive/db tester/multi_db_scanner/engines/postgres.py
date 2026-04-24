from sqlalchemy import create_engine, inspect, text

class PostgresDB:
    def __init__(self, uri: str):
        self.engine = create_engine(uri)
        self.inspector = inspect(self.engine)

    def test_connectivity(self) -> (bool, str):
        try:
            with self.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True, "OK (reachable)"
        except Exception as e:
            return False, str(e)
