from psycopg_pool import ConnectionPool

from .config import settings

pool = ConnectionPool(
    settings.database_url, min_size=1, max_size=5, timeout=5, open=False,
    kwargs={"options": "-c timezone=Asia/Jakarta"},
    check=ConnectionPool.check_connection,
)
