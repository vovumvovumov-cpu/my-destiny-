# JavaGram Auth REST prototype

A small REST service for issuing in-app JavaGram identities and verifying five-digit one-time codes.

**Important:** this is only an authentication API prototype. It is NOT an MTProto server and does not make the existing JavaGram Desktop client able to log in. The client must be changed to call these HTTPS endpoints, or a real compatible MTProto server must be built.

## Current endpoints

- `GET /health` — health check.
- `POST /api/identities` — allocate a `JG-XXXXXXXXXX` identity. Returns a private `owner_token` once; the website must keep it private.
- `POST /api/auth/request-code` — request a five-digit code for an identity. Returns a transaction ID, never the code.
- `GET /api/identities/code?virtual_id=JG-...` with `Authorization: Bearer OWNER_TOKEN` — reserved for the website to display the code.
- `POST /api/auth/verify` — verify a transaction ID and five-digit code.

## Current limitation to fix before testing end-to-end

The first prototype hashes OTPs immediately and therefore cannot display them on the website. A secure delivery mechanism (preferably encrypted short-lived storage, with one-time retrieval and strict owner-token checks) must be implemented before connecting the website. Do not store plaintext OTPs or expose owner tokens in browser logs, URLs, or JavaGram requests.

## Local run

```bash
cd javagram-auth
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python app.py
```

On Windows activate with `.venv\\Scripts\\activate`.

Set `AUTH_DB` to a persistent database path in deployment. For production use HTTPS, a persistent database, request/IP rate limits, audit logging, secret rotation, and backups. Never expose the owner token to the JavaGram client.
