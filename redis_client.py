from redis import Redis
from urllib.parse import urlparse

_redis_instance = None

def get_redis(url: str) -> Redis:
    global _redis_instance
    if _redis_instance is None:
        # DecodeResponses=True to work with strings easily
        _redis_instance = Redis.from_url(url, decode_responses=False)
    return _redis_instance
