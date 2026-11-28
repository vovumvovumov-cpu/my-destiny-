"""Prototype REST authentication service for the JavaGram project.

This is NOT an MTProto server. The JavaGram client must be modified to call
these HTTPS endpoints, or a compatible MTProto server must be implemented.
"""
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from pathlib import Path

from flask import Flask, jsonify, request

app = Flask(__name__)
DB_PATH = os.getenv("AUTH_DB", str(Path(__file__).with_name("auth.sqlite3")))
CODE_TTL = 300
CODE_COOLDOWN = 60
MAX_ATTEMPTS = 5


def db():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS identities (
            virtual_id TEXT PRIMARY KEY,
            owner_token_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS auth_codes (
            transaction_id TEXT PRIMARY KEY,
            virtual_id TEXT NOT NULL,
            code_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            consumed INTEGER NOT NULL DEFAULT 0
        )""")
        con.execute("""CREATE INDEX IF NOT EXISTS idx_auth_codes_identity
                       ON auth_codes(virtual_id, created_at)""")


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def fail(message, status=400):
    return jsonify({"ok": False, "error": message}), status


def bearer_token():
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return header[7:].strip()
    return ""


def owned_identity():
    virtual_id = request.args.get("virtual_id") or request.get_json(silent=True, force=False) and request.get_json().get("virtual_id")
    token = bearer_token()
    if not virtual_id or not token:
        return None
    with db() as con:
        row = con.execute(
            "SELECT owner_token_hash FROM identities WHERE virtual_id=?",
            (virtual_id,),
        ).fetchone()
    if not row or not hmac.compare_digest(row["owner_token_hash"], digest(token)):
        return None
    return virtual_id


@app.get("/health")
def health():
    return jsonify({"ok": True, "service": "javagram-auth-rest", "mode": "prototype"})


@app.post("/api/identities")
def create_identity():
    """Create an in-app identity. Keep owner_token private; it is shown once."""
    for _ in range(10):
        virtual_id = "JG-" + secrets.token_hex(5).upper()
        owner_token = secrets.token_urlsafe(32)
        try:
            with db() as con:
                con.execute(
                    "INSERT INTO identities VALUES (?, ?, ?)",
                    (virtual_id, digest(owner_token), int(time.time())),
                )
            return jsonify({
                "ok": True,
                "virtual_id": virtual_id,
                "owner_token": owner_token,
                "warning": "Save owner_token securely; it is shown only once.",
            }), 201
        except sqlite3.IntegrityError:
            continue
    return fail("Could not allocate identity; retry.", 503)


@app.post("/api/auth/request-code")
def request_code():
    """JavaGram client requests a code for a known virtual ID."""
    data = request.get_json(silent=True) or {}
    virtual_id = str(data.get("virtual_id", "")).strip().upper()
    if not virtual_id:
        return fail("virtual_id is required")
    now = int(time.time())
    with db() as con:
        identity = con.execute(
            "SELECT 1 FROM identities WHERE virtual_id=?", (virtual_id,)
        ).fetchone()
        if not identity:
            return fail("Identity not found", 404)
        recent = con.execute(
            "SELECT created_at FROM auth_codes WHERE virtual_id=? ORDER BY created_at DESC LIMIT 1",
            (virtual_id,),
        ).fetchone()
        if recent and now - recent["created_at"] < CODE_COOLDOWN:
            return fail("Please wait before requesting another code.", 429)
        code = f"{secrets.randbelow(100000):05d}"
        transaction_id = secrets.token_urlsafe(24)
        con.execute(
            """INSERT INTO auth_codes
               (transaction_id, virtual_id, code_hash, created_at, expires_at, attempts, consumed)
               VALUES (?, ?, ?, ?, ?, 0, 0)""",
            (transaction_id, virtual_id, digest(code), now, now + CODE_TTL),
        )
    # The plaintext code is intentionally never returned to the client app.
    # It is retrieved from the owner-only website endpoint.
    app.logger.info("Issued website-visible OTP for %s transaction %s", virtual_id, transaction_id)
    return jsonify({
        "ok": True,
        "transaction_id": transaction_id,
        "expires_in": CODE_TTL,
        "message": "Open the website to view your sign-in code.",
    })


@app.get("/api/identities/code")
def read_code():
    """Website-only polling endpoint; requires the private owner token."""
    virtual_id = owned_identity()
    if not virtual_id:
        return fail("Invalid identity credentials", 401)
    now = int(time.time())
    with db() as con:
        row = con.execute(
            """SELECT transaction_id, code_hash, expires_at, attempts, consumed
               FROM auth_codes WHERE virtual_id=? ORDER BY created_at DESC LIMIT 1""",
            (virtual_id,),
        ).fetchone()
    if not row or row["consumed"] or row["expires_at"] < now:
        return jsonify({"ok": True, "status": "waiting", "code": None})
    # The OTP is stored hashed; never recover it from the database.
    # A short-lived encrypted/plaintext delivery store is needed for display.
    return jsonify({
        "ok": True,
        "status": "code_pending_delivery",
        "message": "This prototype stores only a hash. Add encrypted short-lived code delivery before production.",
        "transaction_id": row["transaction_id"],
        "expires_in": row["expires_at"] - now,
    }), 501


@app.post("/api/auth/verify")
def verify_code():
    """Validate an OTP and issue a prototype session token."""
    data = request.get_json(silent=True) or {}
    transaction_id = str(data.get("transaction_id", "")).strip()
    code = str(data.get("code", "")).strip()
    if not transaction_id or len(code) != 5 or not code.isdigit():
        return fail("transaction_id and a five-digit code are required")
    now = int(time.time())
    with db() as con:
        row = con.execute(
            "SELECT * FROM auth_codes WHERE transaction_id=?",
            (transaction_id,),
        ).fetchone()
        if not row or row["consumed"] or row["expires_at"] < now:
            return fail("Code expired or invalid", 401)
        if row["attempts"] >= MAX_ATTEMPTS:
            return fail("Too many attempts", 429)
        if not hmac.compare_digest(row["code_hash"], digest(code)):
            con.execute(
                "UPDATE auth_codes SET attempts=attempts+1 WHERE transaction_id=?",
                (transaction_id,),
            )
            return fail("Incorrect code", 401)
        con.execute(
            "UPDATE auth_codes SET consumed=1 WHERE transaction_id=?",
            (transaction_id,),
        )
        session_token = secrets.token_urlsafe(48)
    return jsonify({
        "ok": True,
        "virtual_id": row["virtual_id"],
        "session_token": session_token,
        "message": "Prototype session issued. This is not an MTProto authorization key.",
    })


@app.errorhandler(404)
def not_found(_error):
    return fail("Not found", 404)


@app.errorhandler(500)
def server_error(_error):
    app.logger.exception("Unhandled server error")
    return fail("Internal server error", 500)


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
