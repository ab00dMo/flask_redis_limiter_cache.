from flask import Flask, jsonify, request
from config import Config
from redis_client import get_redis
from rate_limiter import rate_limit, before_request_check
from cache_decorator import cache
import time

app = Flask(__name__)
app.config.from_object(Config)
app.config["REDIS_CONN"] = get_redis(app.config["REDIS_URL"])  # shared Redis connection

# Register global before_request for rate limits
app.before_request(before_request_check)

@app.get("/hello")
@rate_limit(limit=1, window=5)      # 1 request per 5 seconds
@rate_limit(limit=2, window=15)     # and max 2 requests per 15 seconds
def hello():
    return jsonify({"message": "Hello, world!"})

# --- Part 2: caching demo ---
@cache(ttl=30)
def slow_compute(x: int, y: int) -> dict:
    time.sleep(2)
    return {"x": x, "y": y, "sum": x + y, "ts": time.time()}

@app.get("/slow")  # GET /slow?x=1&y=2
def slow_endpoint():
    x = int(request.args.get("x", 1))
    y = int(request.args.get("y", 2))
    return jsonify(slow_compute(x, y))

@app.get("/health")
def health():
    # Simple health check and Redis ping
    try:
        pong = app.config["REDIS_CONN"].ping()
    except Exception as e:
        return jsonify({"status": "error", "redis": str(e)}), 500
    return jsonify({"status": "ok", "redis": bool(pong)})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
