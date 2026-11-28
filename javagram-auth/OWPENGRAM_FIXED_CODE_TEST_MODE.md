# Zentrogram MTProto fixed-code test mode

Status: preparation only. The OwpenGram source is not writable through the connected GitHub account, and the available GitHub integration does not expose a fork operation. No server code has been changed or deployed.

## Verified upstream behavior

Repository: https://github.com/owpengram/owpengram-server

The connected account has `pull: true` and `push: false` permission on this upstream repository. Therefore changes cannot be committed there.

In `internal/app/auth/service.go`, the email-login flow generates its code with:

```go
code, err := randomDigits(s.loginEmailCodeLength)
```

The code length is configurable through `TELESRV_LOGIN_EMAIL_CODE_LENGTH` (allowed range 4..10). The webhook sender delivers that generated code using HMAC-SHA256 signed requests.

Important nuance: the auth service also has a `fixedCode` field described as the development fixed code. That existing development behavior must not be confused with the email-login code: the email-login path above explicitly calls `randomDigits(...)`. The website's `AUTH_TEST_MODE` is separate again and affects only the REST prototype.

## Patch to implement in a writable OwpenGram fork

Add two configuration fields to `internal/config/config.go`:

- `TELESRV_AUTH_TEST_MODE` (default false)
- `TELESRV_AUTH_TEST_FIXED_EMAIL_CODE` (default `66666`)

Validate at startup that when test mode is enabled:
- the environment is explicitly non-production;
- the fixed code contains only digits;
- its length equals `TELESRV_LOGIN_EMAIL_CODE_LENGTH`;
- the setting is not silently enabled in production.

Add an option/field to the auth service and change only the email-login generation site. Pseudocode:

```go
var code string
if s.emailAuthTestMode {
    code = s.emailAuthTestFixedCode
} else {
    code, err = randomDigits(s.loginEmailCodeLength)
    if err != nil {
        return "", err
    }
}
```

Wire these fields through the existing constructor/options from `cmd/telesrv/main.go`. Add unit tests for fixed code in test mode, random code in normal mode, invalid config, expiry, one-time use, and attempt limits. Keep webhook signing, delivery, and hashed code storage unchanged. Restrict test mode to internal virtual identities if feasible. Never log codes.

## Private test configuration (not deployed)

```dotenv
TELESRV_LOGIN_EMAIL_CODE_LENGTH=5
TELESRV_AUTH_TEST_MODE=true
TELESRV_AUTH_TEST_FIXED_EMAIL_CODE=66666
TELESRV_EMAIL_CODE_DELIVERY_PROVIDER=webhook
TELESRV_OTP_WEBHOOK_URL=https://YOUR-ZENTROGRAM-DOMAIN/api/otp/webhook
TELESRV_OTP_WEBHOOK_SECRET=SET_THE_SAME_RANDOM_SECRET_ON_BOTH_SERVICES
```

Do not enable fixed codes on a public or production authentication server.

## Acceptance test

1. Request an email-code login for a Zentrogram virtual identity ending in `@zentrogram.invalid`.
2. Verify that test-mode OwpenGram sends `66666` to the website webhook.
3. Enter `66666` in Zentrogram Desktop and verify that the MTProto server accepts it and creates a real MTProto authorization session.
4. Verify expired, reused, and cross-identity codes are rejected.
5. Disable test mode and verify normal random five-digit codes resume.

A website REST session token is not an MTProto authorization key. Success on `/api/auth/verify` does not sign in Zentrogram Desktop.
