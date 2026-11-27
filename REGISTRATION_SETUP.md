# Registration bot for our app

This bot issues unique **in-app virtual identifiers** and five-digit verification
codes for registration in our own application only. These identifiers are not
real telephone numbers, are not assigned by a mobile operator, and cannot
receive SMS or verify accounts on third-party services.

## Start

1. Create a Telegram bot with BotFather.
2. Set these environment variables on the host:
   - `TELEGRAM_BOT_TOKEN`: the bot token (keep it secret; never commit it).
   - `APP_API_SECRET`: a long random secret shared only by this API and your app's backend.
   - `PORT`: the host's HTTP port (usually supplied automatically).
3. Install dependencies: `pip install -r requirements-registration.txt`.
4. Start: `python registration_bot.py`.
5. Each user opens the bot and presses **Start**. The bot assigns a unique virtual
   identifier and shows it in the chat.

The SQLite database is stored in `registration.sqlite3`. Use persistent storage
on the host, or users and codes will be lost on restart/redeploy.

## Connect the app's BACKEND

Do not put `APP_API_SECRET` in browser JavaScript or a mobile app. The app's
backend calls this service.

Request a code:

```http
POST /api/request-code
Content-Type: application/json
X-App-Secret: YOUR_SERVER_SIDE_SECRET

{"number":"+7 777 APP 1234567"}
```

The bot sends a five-digit code to the Telegram account that owns that virtual
identifier. Codes expire after five minutes; a resend cooldown applies.

Verify the code:

```http
POST /api/verify
Content-Type: application/json
X-App-Secret: YOUR_SERVER_SIDE_SECRET

{"number":"+7 777 APP 1234567","code":"01234"}
```

A successful response contains `{"ok":true,"verified":true}`. Only then should
the app backend complete account registration. Add your own account-creation
logic after successful verification.

## Important

- This is not an SMS gateway and does not provide real or rented phone numbers.
- The API secret must remain on the server.
- Use HTTPS in production.
- Configure persistent disk/storage for the SQLite database.
- Add application-specific authorization, abuse monitoring, and rate limits
  before public launch.
