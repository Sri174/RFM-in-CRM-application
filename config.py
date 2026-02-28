from pathlib import Path
from dotenv import load_dotenv
import os
from urllib.parse import quote_plus

# Load .env from project root if present
env_path = Path(__file__).resolve().parent.parent / '.env'
if env_path.exists():
    load_dotenv(env_path)


class Settings:
    def __init__(self):
        self.db_user: str = os.getenv("DB_USER", "newuser")
        self.db_pass: str = os.getenv("DB_PASS", "madina@123")
        self.db_host: str = os.getenv("DB_HOST", "200.1.50.113")
        self.db_port: int = int(os.getenv("DB_PORT", 3306))
        # default DB name set to the requested database
        self.db_name: str = os.getenv("DB_NAME", "renocrmonline")

    @property
    def database_url(self) -> str:
        user = quote_plus(self.db_user)
        password = quote_plus(self.db_pass)
        host = self.db_host
        return f"mysql+pymysql://{user}:{password}@{host}:{self.db_port}/{self.db_name}?charset=utf8mb4"


settings = Settings()
