# Zentrogram Auth — Google sign-in prototype

This service now has a Google OpenID Connect sign-in page. Users click **Продолжить с Google**, authenticate on Google's own page, and return with a server-side session. The app never asks for or receives a Google password.

## Required environment

- `GOOGLE_CLIENT_ID` — OAuth 2.0 Web application client ID.
- `GOOGLE_CLIENT_SECRET` — matching client secret.
- `FLASK_SECRET_KEY` — long random secret used to sign the session cookie.
- `COOKIE_SECURE=true` — keep enabled behind HTTPS (use false only for local HTTP development).
- `AUTH_DB` — persistent SQLite database path.

In Google Cloud Console, configure the OAuth consent screen and create an OAuth client of type **Web application**. Add the exact deployed origin as an authorized JavaScript origin and `https://YOUR-DOMAIN/auth/google/callback` as an authorized redirect URI. Never commit credentials or paste them into chat.

Generate a Flask secret locally with:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Routes

- `GET /` — Zentrogram sign-in page.
- `GET /auth/google` — starts the Google OIDC authorization flow.
- `GET /auth/google/callback` — validates Google's OIDC response and creates/updates the local user.
- `GET /api/me` — returns the signed-in user's basic profile.
- `POST /auth/logout` — clears the local session.
- `GET /health` — service health.

Google's stable `sub` claim is the account key; email is stored as profile data and must be verified by Google. Session cookies are HttpOnly and SameSite=Lax; Secure is enabled by default.

## Important integration boundary

**This is Google website authentication only. It does not yet create an OwpenGram/MTProto account or an MTProto authorization key.** The desktop client still uses its existing MTProto login flow, and the website session cannot be substituted for an MTProto session. The next engineering stage is a trusted server-side account-linking/provisioning protocol between Google identity and the OwpenGram server, followed by a client-side login flow. Do not claim end-to-end Zentrogram messenger login until that bridge exists and is tested.

The legacy virtual-number REST endpoints remain in the backend for rollback during development, but the new website interface no longer exposes them. Remove them after the Google-to-MTProto migration is complete.

## Run locally

```bash
python -m venv .venv
pip install -r requirements.txt
export FLASK_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export COOKIE_SECURE=false
export GOOGLE_CLIENT_ID="..."
export GOOGLE_CLIENT_SECRET="..."
python app.py
```

For production, use HTTPS, set `COOKIE_SECURE=true`, use a persistent database, configure rate limiting and backups, and keep secrets in the hosting provider's secret manager.
