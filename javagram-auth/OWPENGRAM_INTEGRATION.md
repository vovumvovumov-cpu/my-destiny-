# Zentrogram ↔ OwpenGram integration

This is the deployment hand-off configuration for the internal virtual-number login flow.

## OwpenGram server environment

Copy `owpengram.env.example` into the OwpenGram server environment and replace the webhook URL and shared secret. The relevant settings are:

- `TELESRV_EMAIL_SIGNUP_ENABLE=true`
- `TELESRV_EMAIL_CODE_DELIVERY_PROVIDER=webhook`
- `TELESRV_LOGIN_EMAIL_CODE_LENGTH=5`
- `TELESRV_OTP_WEBHOOK_URL=https://YOUR-DOMAIN/api/otp/webhook`
- `TELESRV_OTP_WEBHOOK_SECRET=<same secret as website OTP_WEBHOOK_SECRET>`

The five-digit setting is important: the website adapter deliberately accepts exactly five digits. The server webhook sends HMAC-SHA256 in `X-Telesrv-Signature`, timestamp in `X-Telesrv-Timestamp`, and the recipient alias in the form `777XXXXXXX@zentrogram.invalid`. The website validates the signature, timestamp, purpose, channel, expiry, identity ownership mapping and idempotency key before storing the encrypted code.

## Website environment

Set these variables on the website service:

- `OTP_WEBHOOK_SECRET`: exactly the same random secret configured on OwpenGram.
- `AUTH_ENCRYPTION_KEY`: generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
- `AUTH_DB`: path on persistent storage, for example `/var/data/auth.sqlite3`.

Keep the encryption key and webhook secret private. Do not put either in browser code or commit real values to Git.

## Number mapping

The website displays a number like `+7 777 123-45-67`. The desktop client converts its digits to the OwpenGram synthetic email-phone alias `8887771234567q0zentrogramq1invalid` (the `q0` and `q1` sequences encode `@` and `.`). OwpenGram decodes this to `7771234567@zentrogram.invalid`. The webhook recipient is mapped back to the canonical website identity key `+77771234567`.

These are internal virtual login identifiers, not SIM numbers and not SMS-capable telephone subscriptions.

## What is and is not connected yet

The website receiver and client-side number encoding are committed. This configuration makes the server-to-website OTP route explicit, but the live connection still requires:
1. Deploying the website with persistent storage and the two secrets above.
2. Deploying OwpenGram with PostgreSQL/Redis or its supported bundled setup, public MTProto TCP endpoint and this environment configuration.
3. Adding the OwpenGram server's host, port and RSA public key to the Zentrogram client's server list.
4. Testing first-time signup and returning login end to end.

A GitHub commit cannot set deployment secrets, provision a public server, or establish the MTProto TCP endpoint. Do not treat this integration as live until the end-to-end test succeeds.
