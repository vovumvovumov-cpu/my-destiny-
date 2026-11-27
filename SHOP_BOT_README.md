# Telegram shop bot

## What's included
- Four menu buttons: free number, anonymous number, short-number section (+777), NFT username.
- Inline navigation and a back button.
- Placeholder catalog text until a legitimate supplier and catalog are configured.

## Run
1. Install Python 3.10+.
2. Install dependencies: `pip install -r requirements-shop.txt`.
3. Create a bot with @BotFather.
4. Set the new bot token as environment variable `TELEGRAM_BOT_TOKEN`. Do not put the token in source code, GitHub, or chat.
5. Start it with `python shop_bot.py`.

macOS/Linux:
```bash
export TELEGRAM_BOT_TOKEN="your-new-token"
python shop_bot.py
```

Windows PowerShell:
```powershell
$env:TELEGRAM_BOT_TOKEN="your-new-token"
python shop_bot.py
```

## Limitations
This is the menu and catalog shell only. It does not rent numbers, take payments, or receive/forward SMS verification codes. The +777 label is not proof that this is a valid or available phone-number range; confirm the numbering format and availability with a legitimate provider before listing products.
