import hashlib
import json
import pickle
import typing as t
from functools import wraps
from flask import current_app

def _hash_args(func_qualname: str, args: t.Tuple, kwargs: dict) -> str:
    payload = json.dumps([func_qualname, args, kwargs], sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

def cache(ttl: int = 30, key_prefix: str = "cache"):

    def decorator(func):
        qual = f"{func.__module__}.{getattr(func, '__qualname__', func.__name__)}"

        @wraps(func)
        def wrapper(*args, **kwargs):
            r = current_app.config["REDIS_CONN"]
            key = f"{key_prefix}:{qual}:{_hash_args(qual, args, kwargs)}"
            cached = r.get(key)
            if cached is not None:
                # Stored as bytes via pickle
                return pickle.loads(cached)
            result = func(*args, **kwargs)
            r.setex(key, ttl, pickle.dumps(result))
            return result
        return wrapper
    return decorator
