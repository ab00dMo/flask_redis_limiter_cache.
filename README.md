# Flask + Redis: Custom Rate Limiter & Caching (from scratch)

This repo demonstrates:

1) **Custom rate limiting** using Redis (no Flask-Limiter): stackable decorators and a global `before_request` enforcer.
2) **Custom caching** using Redis (no Flask-Caching): a decorator that caches any function result by args/kwargs with TTL.

## Quickstart

### 0) Prereqs
- Python 3.11+
- Redis (local or Docker). On Windows without Docker, use **Memurai** (Redis-compatible).

### 1) Clone & Install
```bash
git clone <your-repo-url>.git
cd flask_redis_limiter_cache
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` if needed (e.g., `REDIS_URL=redis://localhost:6379/0`).

### 2) Start Redis

**Option A — Docker (recommended):**
```bash
docker compose up -d redis
```

**Option B — Local Redis:**
- macOS (Homebrew): `brew install redis && redis-server`
- Linux: install via your package manager.
- **Windows w/o Docker:** install **Memurai** (Community Edition) and keep the default port 6379.

Verify:
```bash
redis-cli -u redis://localhost:6379 ping
# -> PONG
```

### 3) Run the app
```bash
export FLASK_APP=app.py
flask run --host=0.0.0.0 --port=5000
# or via Docker (app + redis):
docker compose up --build
```

## Endpoints

- `GET /health` — pings Redis and returns status.
- `GET /hello` — demo **rate limiting**:
  - `@rate_limit(limit=1, window=5)` **and** `@rate_limit(limit=2, window=15)` are stacked.
  - Make 3 quick requests to see `429 Too Many Requests` and `Retry-After` header.

- `GET /slow?x=1&y=2` — demo **caching** with `@cache(ttl=30)`:
  - The first hit sleeps ~2s then returns `{x,y,sum,ts}`.
  - Re-hit with the **same query args** within 30s → instant response + identical `ts`.
  - Different args create a different cache key.

## How the rate limiter works (sliding window)

We use a Redis **sorted set** per `(endpoint + client IP + window)`:

- Remove timestamps older than `now - window`.
- Add current timestamp.
- If `ZCARD` exceeds `limit`, we block with 429 and compute `Retry-After` based on the earliest timestamp.

Supports **multiple decorators** on the same endpoint because we collect all attached limits in a **`before_request`** hook:

```python
@app.get("/hello")
@rate_limit(limit=1, window=5)
@rate_limit(limit=2, window=15)
def hello():
    return jsonify({"message": "Hello, world!"})
```

## How the caching works

The `@cache(ttl=...)` decorator:

- Builds a stable key from `function module + qualname + args + kwargs` (JSON, SHA-256).
- On hit: `GET` + unpickle → returns cached object.
- On miss: compute, then `SETEX` with TTL.

> Security note: We pickle only values we stored ourselves; do **not** accept untrusted cache writes.

## Demo with `curl`

```bash
# Health
curl -i localhost:5000/health

# Rate limit demo
curl -i localhost:5000/hello
curl -i localhost:5000/hello
curl -i localhost:5000/hello   # expect 429 with Retry-After

# Caching demo
time curl -s localhost:5000/slow?x=3&y=4 | jq .
time curl -s localhost:5000/slow?x=3&y=4 | jq .   # faster, same ts
```

## GitHub: publish & run

```bash
git init
git add .
git commit -m "Custom Redis rate limiter + caching from scratch"
git branch -M main
git remote add origin <YOUR_GITHUB_REPO_URL>
git push -u origin main
```

Then on a server/another machine:
```bash
git clone <YOUR_GITHUB_REPO_URL>
cd flask_redis_limiter_cache
pip install -r requirements.txt
cp .env.example .env
flask run --host=0.0.0.0 --port=5000
```

## Notes

- No Flask-Limiter / Flask-Caching used.
- Works with Redis or Memurai (Windows).
- If behind a proxy, configure trusted proxies or use `ProxyFix` to get the real client IP.
- You can add your own scopes by passing `scope="mykey"` in `@rate_limit(...)`.
- Extend the cache key with a `key_prefix` if you want namespacing per feature.
