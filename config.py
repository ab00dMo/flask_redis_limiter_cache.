import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    JSON_SORT_KEYS = False
