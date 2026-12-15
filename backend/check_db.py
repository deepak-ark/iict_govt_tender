import sys
sys.path.insert(0, '.')

# Force reload settings from the updated .env
from app.core.config import Settings
settings = Settings()  # fresh instance bypassing lru_cache

print("DB URI:", settings.sqlalchemy_database_uri)
print()

import pymysql
try:
    conn = pymysql.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        database=settings.DB_NAME
    )
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    count = cursor.fetchone()[0]
    print(f"DB connection: OK  |  users table has {count} row(s)")
    conn.close()
    print("\nFIX CONFIRMED: Login API should now work!")
except Exception as e:
    print(f"ERROR: {type(e).__name__}: {e}")
