import time
import typing as t
from functools import wraps
from flask import current_app, g, request
from redis import Redis

# ---------- Utilities ----------
def _now() -> float:
    return time.time()

def _client_ip() -> str:
    # Try common headers first; fall back to remote_addr
    # NOTE: In production behind a proxy, ensure trusted proxies or use werkzeug.middleware.proxy_fix
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        # client, proxy1, proxy2, ...
        return xff.split(",")[0].strip()
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip.strip()
    return request.remote_addr or "unknown"

class RateLimiter:
    """Sliding-window rate limiter backed by Redis sorted sets.

    For each (key, window) we store timestamps (epoch seconds) in a ZSET.
    Before admitting a request, we remove timestamps older than 'now - window'
    and check the remaining size.
    """

    def __init__(self, redis: Redis):
        self.redis = redis

    def _bucket_key(self, key: str, window: int) -> str:
        return f"rl:{key}:{window}s"

    def consume(self, key: str, limit: int, window: int) -> t.Tuple[bool, int]:
        """Try to consume a token for (key, window).

        Returns (allowed, retry_after_seconds).
        If not allowed, retry_after_seconds indicates when to try again.
        """
        now = _now()
        rkey = self._bucket_key(key, window)
        pipe = self.redis.pipeline()
        # Remove old entries outside the window
        pipe.zremrangebyscore(rkey, 0, now - window)
        # Add current timestamp (as score and member - unique)
        member = f"{now:.6f}".encode()
        pipe.zadd(rkey, {member: now})
        # Get current count
        pipe.zcard(rkey)
        # Set expiry to window seconds for cleanup
        pipe.expire(rkey, window)
        _, _, count, _ = pipe.execute()
        if count is None:
            count = 0
        if count > limit:
            # Over the limit. Find earliest timestamp to compute retry-after
            oldest = self.redis.zrange(rkey, 0, 0, withscores=True)
            if oldest:
                oldest_ts = oldest[0][1]
                retry_after = max(0, int(oldest_ts + window - now))
            else:
                retry_after = window
            return False, retry_after
        return True, 0

# ---------- Decorator machinery ----------
def rate_limit(limit: int, window: int, scope: t.Optional[str] = None):
    """Decorator to register a rate limit on a view function.

    - limit: max number of requests within 'window' seconds
    - window: length of the sliding window in seconds
    - scope: optional scope string; if not given, it's derived from endpoint + client IP
    """
    def decorator(func):
        # Attach this limit to the function for collection by before_request
        rl = getattr(func, "__rate_limits__", [])
        rl.append({"limit": int(limit), "window": int(window), "scope": scope})
        setattr(func, "__rate_limits__", rl)

        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)
        return wrapper
    return decorator

def before_request_check():
    """Flask before_request hook to enforce any @rate_limit decorators.

    Supports stacking multiple @rate_limit decorators on a single endpoint.
    Collects headers to communicate limits and remaining tokens.
    """
    view_func = current_app.view_functions.get(request.endpoint)
    if not view_func:
        return  # static or missing
    limits = getattr(view_func, "__rate_limits__", [])
    if not limits:
        return

    # Build a per-endpoint base key. Users can pass a custom scope in the decorator.
    base_key = f"{request.method}:{request.endpoint}:{_client_ip()}"

    limiter = RateLimiter(current_app.config["REDIS_CONN"])  # type: ignore

    # We'll store headers for the *tightest* window as a convenience
    tightest_retry = 0
    for entry in limits:
        window = int(entry["window"])
        limit = int(entry["limit"])
        scope = entry.get("scope") or base_key
        composed_key = scope  # already includes endpoint+ip by default
        allowed, retry_after = limiter.consume(composed_key, limit=limit, window=window)
        if not allowed:
            # If any limit is exceeded, block the request
            from flask import jsonify, make_response
            tightest_retry = max(tightest_retry, retry_after)
            resp = make_response(jsonify({
                "error": "rate_limited",
                "message": "Too Many Requests",
                "retry_after": tightest_retry,
            }), 429)
            # Helpful headers
            resp.headers["Retry-After"] = str(tightest_retry)
            resp.headers["X-RateLimit-Limit"] = str(limit)
            resp.headers["X-RateLimit-Window"] = str(window)
            return resp

    # If all limits pass, proceed.
    return
