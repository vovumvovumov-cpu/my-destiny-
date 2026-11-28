# JavaGram Auth — website + REST prototype

This service includes a small Russian-language website and a REST API for internal JavaGram identities. These are virtual app IDs, not phone numbers; they do not receive SMS.

## Website
Run the service and open `/`. Click **Получить ID**. The browser stores the private owner token in localStorage on that device. The page polls for a code and displays it after the JavaGram client requests one.

Keep the browser profile/device private. Clearing browser storage loses access to the identity's code display; there is no recovery flow yet. Do not share the owner token.

## API
- `GET /` — website.
- `GET /health` — health check.
- `POST /api/identities` — create a `JG-XXXXXXXXXX` identity; returns a private `owner_token` once.
- `POST /api/auth/request-code` — client requests a code with JSON `{"virtual_id":"JG-..."}`; returns a transaction ID, not the code.
- `GET /api/identities/code?virtual_id=JG-...` — website retrieves the active code using `Authorization: Bearer OWNER_TOKEN`.
- `POST /api/auth/verify` — verify JSON `{"transaction_id":"...","code":"12345"}`; returns a prototype REST session token.

Codes expire after five minutes, requests are limited to one per identity per minute, and verification allows at most five attempts. Codes are encrypted for website display and hashed for verification. The encryption key must be configured before code requests are enabled.

## Run locally

From this directory:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set the generated value as `AUTH_ENCRYPTION_KEY`, then run `python app.py`. Open `http://localhost:8000`.

For deployment, run `gunicorn app:app` from this directory. Set `AUTH_DB` to a persistent disk path and keep `AUTH_ENCRYPTION_KEY` secret and stable across deploys. Use HTTPS, IP-level rate limiting, backups, monitoring, and a secure owner-token recovery process before production.

## Important integration boundary

This is a REST authentication prototype, **not an MTProto server**. The existing JavaGram Desktop client will not accept these IDs/codes until its login UI and authentication flow are deliberately modified to call this API and then use an application session model compatible with the rest of the client. The returned REST session token is not an MTProto authorization key. Do not point the client at this service as if it were a Telegram/MTProto server.
