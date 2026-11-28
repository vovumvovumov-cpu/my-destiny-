# JavaGram Auth REST prototype

REST service for creating in-app JavaGram identities and issuing five-digit one-time login codes.

> **Important:** this is not an MTProto server. The current JavaGram Desktop client will not log in through it until its login flow is modified to call this API, or a compatible MTProto server is implemented.

## API

- `GET /health` — health check.
- `POST /api/identities` — create a `JG-XXXXXXXXXX` identity. Returns a private `owner_token` once.
- `POST /api/auth/request-code` — client requests a code using JSON `{"virtual_id":"JG-..."}`. Returns a transaction ID, not the code.
- `GET /api/identities/code?virtual_id=JG-...` — website retrieves the active code using `Authorization: Bearer OWNER_TOKEN`.
- `POST /api/auth/verify` — verify JSON `{"transaction_id":"...","code":"12345"}`; returns a prototype REST session token.

Codes expire after five minutes, requests are rate-limited per identity to one per minute, and verification allows at most five attempts. Codes are stored encrypted for website display and hashed for verification. The encryption key must be configured before code requests are enabled.

## Run locally

```bash
cd javagram-auth
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows:
# .venv\\Scripts\\activate
pip install -r requirements.txt
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set the generated value as `AUTH_ENCRYPTION_KEY`, then run:

```bash
python app.py
```

For deployment, use `gunicorn app:app` from this directory. Set `AUTH_DB` to a persistent disk path and keep `AUTH_ENCRYPTION_KEY` secret and stable across deploys. Use HTTPS, IP-level rate limiting, backups, monitoring, and a secure owner-token recovery process before production.

The website must keep `owner_token` private; never put it in a URL, browser logs, or JavaGram client requests. A REST session token is not an MTProto authorization key.
