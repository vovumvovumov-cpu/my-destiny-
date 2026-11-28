# Zentrogram Auth — website + REST prototype

This service includes a small Russian-language website and a REST API for internal Zentrogram identities. The website issues internal virtual phone numbers in the format `+7 777 777-77-77`. They are not SIM cards or real carrier numbers and do not receive SMS from third-party services.

## Website
Run the service and open `/`. Click **Получить виртуальный номер**. The assigned number is shown in international-style `+7 XXX XXX-XX-XX` format. The browser stores the private owner token in localStorage on that device. The page polls for a code and displays it after the Zentrogram client requests one.

Keep the browser profile/device private. Clearing browser storage loses access to the identity's code display; there is no recovery flow yet. Do not share the owner token.

## API
- `GET /` — website.
- `GET /health` — health check.
- `POST /api/identities` — create a unique internal virtual phone identity with the display format `+7 777 XXX-XX-XX`; returns the canonical key `+7777XXXXXXX` and a private `owner_token` once.
- `POST /api/auth/request-code` — client requests a code with JSON `{"virtual_id":"+7777XXXXXXX"}`; returns a transaction ID, not the code.
- `GET /api/identities/code?virtual_id=+7XXXXXXXXXX` — website retrieves the active code using `Authorization: Bearer OWNER_TOKEN`.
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

This is a REST authentication prototype, **not an MTProto server**. The existing Zentrogram Desktop client will not accept these IDs/codes until its login UI and authentication flow are deliberately modified to call this API and then use an application session model compatible with the rest of the client. The returned REST session token is not an MTProto authorization key. Do not point the client at this service as if it were a Telegram/MTProto server.

## Zentrogram MTProto integration (adapter added)

The webhook endpoint adapts an MTProto server that supports email-as-identity and the Telesrv OTP webhook v1 protocol. The planned mapping converts a visible ID such as `+7 777 777-77-77` to the internal alias `7777777777@zentrogram.invalid`. The MTProto server encodes that alias using its existing synthetic-email phone representation; the alias is not a real mailbox.

Configure the MTProto server with:
- `TELESRV_EMAIL_SIGNUP_ENABLE=true`
- `TELESRV_EMAIL_CODE_DELIVERY_PROVIDER=webhook`
- `TELESRV_LOGIN_EMAIL_CODE_LENGTH=5`
- `TELESRV_OTP_WEBHOOK_URL=https://YOUR-DOMAIN/api/otp/webhook`
- `TELESRV_OTP_WEBHOOK_SECRET` equal to this app's `OTP_WEBHOOK_SECRET`

The website continues to poll `GET /api/identities/code` with its private owner token. The code is generated and verified by the MTProto server; the website only receives and displays it. The REST `/api/auth/verify` token is not used by Zentrogram.

**Important:** this is the server-to-website delivery adapter only. The Zentrogram desktop login screen still needs a client patch to accept `+7XXXXXXXXXX`, preserve the synthetic alias through the login flow, and send the code through MTProto. No MTProto server has been deployed or connected yet.

## Deployment hand-off

See [`OWPENGRAM_INTEGRATION.md`](OWPENGRAM_INTEGRATION.md) for the exact shared-secret and five-digit OTP configuration, and [`owpengram.env.example`](owpengram.env.example) for the OwpenGram environment template. The live server and website still need to be deployed and connected before login works end to end.
