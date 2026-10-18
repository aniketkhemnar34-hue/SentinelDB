import oracledb
from config import Config

_pool = None


def get_pool():
    """Create the connection pool on first use."""
    global _pool
    if _pool is None:
        _pool = oracledb.create_pool(
            user=Config.ORACLE_USER,
            password=Config.ORACLE_PASSWORD,
            dsn=Config.ORACLE_DSN,
            min=1,
            max=5,
            increment=1,
        )
    return _pool


def get_connection():
    """Get a connection from the pool. Always close it (use 'with')."""
    return get_pool().acquire()


def check_connection():
    """Simple connectivity test: SELECT 1 FROM dual."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM dual")
            return cur.fetchone()[0] == 1
