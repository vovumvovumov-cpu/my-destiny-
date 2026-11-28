"""REST bridge for Zentrogram virtual phone identities; not an MTProto server."""
import hashlib, hmac, os, re, secrets, sqlite3, time
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory, redirect, url_for, session
from authlib.integrations.flask_client import OAuth
from cryptography.fernet import Fernet, InvalidToken

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024
app.secret_key = os.getenv("FLASK_SECRET_KEY", "")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "true").lower() == "true",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30)
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
oauth = OAuth(app)
if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and app.secret_key:
    oauth.register(name="google",
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_id=GOOGLE_CLIENT_ID, client_secret=GOOGLE_CLIENT_SECRET,
        client_kwargs={"scope": "openid email profile"})
OTP_WEBHOOK_SECRET = os.getenv('OTP_WEBHOOK_SECRET', '')
# Fixed OTP is available only for an explicitly enabled local/test deployment.
AUTH_TEST_MODE = os.getenv("AUTH_TEST_MODE", "").lower() == "true"
AUTH_TEST_FIXED_CODE = os.getenv("AUTH_TEST_FIXED_CODE", "66666")
DB_PATH = os.getenv("AUTH_DB", str(Path(__file__).with_name("auth.sqlite3")))
KEY = os.getenv("AUTH_ENCRYPTION_KEY", "")
CODE_TTL, COOLDOWN, MAX_ATTEMPTS = 300, 60, 5
SESSION_TTL = 60 * 60 * 24 * 30

def connect():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    return con

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def fail(message, status=400):
    return jsonify({"ok": False, "error": message}), status

def init_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS google_users (
            google_sub TEXT PRIMARY KEY, email TEXT NOT NULL, name TEXT NOT NULL DEFAULT '',
            picture TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL, last_login INTEGER NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS identities (
            virtual_id TEXT PRIMARY KEY, owner_hash TEXT NOT NULL, created_at INTEGER NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS auth_codes (
            transaction_id TEXT PRIMARY KEY, virtual_id TEXT NOT NULL, code_hash TEXT NOT NULL,
            encrypted_code TEXT, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0, consumed INTEGER NOT NULL DEFAULT 0)""")
        con.execute("""CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY, virtual_id TEXT NOT NULL, created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS otp_deliveries (delivery_id TEXT PRIMARY KEY, received_at INTEGER NOT NULL)""")
        columns = {r["name"] for r in con.execute("PRAGMA table_info(auth_codes)")}
        if "encrypted_code" not in columns:
            con.execute("ALTER TABLE auth_codes ADD COLUMN encrypted_code TEXT")

def get_cipher():
    if not KEY:
        return None
    try:
        return Fernet(KEY.encode("ascii"))
    except Exception:
        return None

@app.get("/")
def website():
    return send_from_directory(Path(__file__).parent, "index.html")

@app.get("/health")
def health():
    return jsonify({"ok": True, "service": "javagram-auth-rest", "mode": "prototype"})

@app.post("/api/identities")
def create_identity():
    for _ in range(10):
        national = "777" + f"{secrets.randbelow(10**7):07d}"
        virtual_id, owner_token = "+7" + national, secrets.token_urlsafe(32)
        try:
            with connect() as con:
                con.execute("INSERT INTO identities VALUES (?, ?, ?)",
                            (virtual_id, digest(owner_token), int(time.time())))
            phone_number = f"+7 {national[:3]} {national[3:6]}-{national[6:8]}-{national[8:10]}"
            return jsonify({"ok": True, "virtual_id": virtual_id, "phone_number": phone_number, "owner_token": owner_token}), 201
        except sqlite3.IntegrityError:
            continue
    return fail("Could not allocate identity; retry.", 503)

@app.post("/api/auth/request-code")
def request_code():
    cipher = get_cipher()
    if not cipher:
        return fail("Server encryption key is missing or invalid.", 503)
    data = request.get_json(silent=True) or {}
    virtual_id = str(data.get("virtual_id", "")).strip().upper()
    if not virtual_id:
        return fail("virtual_id is required")
    now = int(time.time())
    with connect() as con:
        if not con.execute("SELECT 1 FROM identities WHERE virtual_id=?", (virtual_id,)).fetchone():
            return fail("Identity not found", 404)
        recent = con.execute("SELECT created_at FROM auth_codes WHERE virtual_id=? ORDER BY created_at DESC LIMIT 1",
                             (virtual_id,)).fetchone()
        if recent and now - recent["created_at"] < COOLDOWN:
            return fail("Please wait before requesting another code.", 429)
        code = AUTH_TEST_FIXED_CODE if AUTH_TEST_MODE else f"{secrets.randbelow(100000):05d}"
        if AUTH_TEST_MODE and not re.fullmatch(r"[0-9]{5}", code):
            return fail("AUTH_TEST_FIXED_CODE must contain exactly five digits.", 503)
        transaction_id = secrets.token_urlsafe(24)
        encrypted = cipher.encrypt(code.encode()).decode()
        con.execute("""INSERT INTO auth_codes
            (transaction_id, virtual_id, code_hash, encrypted_code, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (transaction_id, virtual_id, digest(code), encrypted, now, now + CODE_TTL))
    return jsonify({"ok": True, "transaction_id": transaction_id, "expires_in": CODE_TTL})

@app.get("/api/identities/code")
def read_code():
    virtual_id = request.args.get("virtual_id", "").strip().upper()
    token = request.headers.get("Authorization", "")
    token = token[7:].strip() if token.startswith("Bearer ") else ""
    if not virtual_id or not token:
        return fail("Owner credentials required.", 401)
    with connect() as con:
        owner = con.execute("SELECT owner_hash FROM identities WHERE virtual_id=?", (virtual_id,)).fetchone()
        if not owner or not hmac.compare_digest(owner["owner_hash"], digest(token)):
            return fail("Invalid identity credentials.", 401)
        row = con.execute("""SELECT * FROM auth_codes WHERE virtual_id=?
            ORDER BY created_at DESC LIMIT 1""", (virtual_id,)).fetchone()
    now, cipher = int(time.time()), get_cipher()
    if not row or row["consumed"] or row["expires_at"] < now:
        return jsonify({"ok": True, "status": "waiting", "code": None})
    if not cipher or not row["encrypted_code"]:
        return fail("Code delivery is not configured.", 503)
    try:
        code = cipher.decrypt(row["encrypted_code"].encode()).decode()
    except (InvalidToken, ValueError):
        return fail("Code delivery temporarily unavailable.", 503)
    return jsonify({"ok": True, "status": "ready", "transaction_id": row["transaction_id"],
                    "code": code, "expires_in": row["expires_at"] - now})

@app.post("/api/auth/verify")
def verify_code():
    data = request.get_json(silent=True) or {}
    transaction_id, code = str(data.get("transaction_id", "")).strip(), str(data.get("code", "")).strip()
    if not transaction_id or len(code) != 5 or not code.isdigit():
        return fail("transaction_id and a five-digit code are required")
    now = int(time.time())
    with connect() as con:
        row = con.execute("SELECT * FROM auth_codes WHERE transaction_id=?", (transaction_id,)).fetchone()
        if not row or row["consumed"] or row["expires_at"] < now:
            return fail("Code expired or invalid.", 401)
        if row["attempts"] >= MAX_ATTEMPTS:
            return fail("Too many attempts.", 429)
        if not hmac.compare_digest(row["code_hash"], digest(code)):
            con.execute("UPDATE auth_codes SET attempts=attempts+1 WHERE transaction_id=?", (transaction_id,))
            return fail("Incorrect code.", 401)
        con.execute("UPDATE auth_codes SET consumed=1, encrypted_code=NULL WHERE transaction_id=?", (transaction_id,))
        session = secrets.token_urlsafe(48)
        con.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)",
                    (digest(session), row["virtual_id"], now, now + SESSION_TTL))
    return jsonify({"ok": True, "virtual_id": row["virtual_id"], "session_token": session,
                    "expires_in": SESSION_TTL,
                    "message": "REST session only; not an MTProto authorization key."})

@app.post("/api/otp/webhook")
def receive_otp_webhook():
    """Receive an MTProto-issued email OTP for website display."""
    if not OTP_WEBHOOK_SECRET:
        return fail("OTP webhook secret is not configured.", 503)
    raw = request.get_data(cache=True)
    timestamp = request.headers.get("X-Telesrv-Timestamp", "")
    supplied = request.headers.get("X-Telesrv-Signature", "")
    try:
        sent_at = int(timestamp)
    except (TypeError, ValueError):
        return fail("Invalid webhook timestamp.", 401)
    now = int(time.time())
    if abs(now - sent_at) > 300:
        return fail("Webhook timestamp expired.", 401)
    expected = "sha256=" + hmac.new(OTP_WEBHOOK_SECRET.encode(), timestamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(supplied, expected):
        return fail("Invalid webhook signature.", 401)
    data = request.get_json(silent=True) or {}
    delivery_id = str(data.get("delivery_id", "")).strip()
    recipient = str(data.get("recipient", "")).strip().lower()
    code = str(data.get("code", "")).strip()
    purpose = str(data.get("purpose", "")).strip()
    channel = str(data.get("channel", "")).strip()
    try:
        expires_in = int(data.get("expires_in", 0))
    except (TypeError, ValueError):
        expires_in = 0
    match = re.fullmatch(r"([0-9]{10})@zentrogram\.invalid", recipient)
    if (not match or not delivery_id or len(delivery_id) > 160 or not re.fullmatch(r"[0-9]{5}", code)
            or purpose != "login_email" or channel != "email" or expires_in < 1 or expires_in > CODE_TTL):
        return fail("Unsupported or invalid OTP delivery.", 400)
    virtual_id = "+7" + match.group(1)
    cipher = get_cipher()
    if not cipher:
        return fail("Server encryption key is missing or invalid.", 503)
    encrypted = cipher.encrypt(code.encode()).decode()
    with connect() as con:
        if not con.execute("SELECT 1 FROM identities WHERE virtual_id=?", (virtual_id,)).fetchone():
            return fail("Virtual identity not found.", 404)
        existing = con.execute("SELECT 1 FROM otp_deliveries WHERE delivery_id=?", (delivery_id,)).fetchone()
        if existing:
            return jsonify({"accepted": True, "message_id": delivery_id})
        con.execute("INSERT INTO otp_deliveries VALUES (?, ?)", (delivery_id, now))
        con.execute("""INSERT INTO auth_codes (transaction_id, virtual_id, code_hash, encrypted_code, created_at, expires_at, attempts, consumed) VALUES (?, ?, ?, ?, ?, ?, 0, 0)""",
                    (delivery_id, virtual_id, digest(code), encrypted, now, now + expires_in))
    return jsonify({"accepted": True, "message_id": delivery_id})


@app.get("/auth/google")
def google_login():
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET or not app.secret_key:
        return fail("Google OAuth is not configured on the server.", 503)
    return oauth.google.authorize_redirect(url_for("google_callback", _external=True))


@app.get("/auth/google/callback")
def google_callback():
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET or not app.secret_key:
        return fail("Google OAuth is not configured on the server.", 503)
    try:
        token = oauth.google.authorize_access_token()
        userinfo = token.get("userinfo") or oauth.google.userinfo(token=token).json()
    except Exception:
        app.logger.exception("Google OAuth callback failed")
        return fail("Google sign-in failed. Please try again.", 401)
    google_sub = str(userinfo.get("sub", "")).strip()
    email = str(userinfo.get("email", "")).strip().lower()
    if not google_sub or not email or userinfo.get("email_verified") is not True:
        return fail("Google did not provide a verified email identity.", 401)
    now = int(time.time())
    with connect() as con:
        con.execute("""INSERT INTO google_users
            (google_sub, email, name, picture, created_at, last_login)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(google_sub) DO UPDATE SET email=excluded.email,
            name=excluded.name, picture=excluded.picture, last_login=excluded.last_login""",
            (google_sub, email, str(userinfo.get("name", ""))[:200],
             str(userinfo.get("picture", ""))[:1000], now, now))
    session.clear()
    session["google_sub"] = google_sub
    session.permanent = True
    return redirect("/")


@app.get("/api/me")
def current_user():
    google_sub = session.get("google_sub")
    if not google_sub:
        return fail("Not signed in.", 401)
    with connect() as con:
        user = con.execute("SELECT email, name, picture, created_at FROM google_users WHERE google_sub=?",
                           (google_sub,)).fetchone()
    if not user:
        session.clear()
        return fail("Session expired.", 401)
    return jsonify({"ok": True, "user": dict(user)})


@app.post("/auth/logout")
def google_logout():
    session.clear()
    return jsonify({"ok": True})


@app.errorhandler(404)
def missing(_):
    return fail("Not found.", 404)

init_db()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
