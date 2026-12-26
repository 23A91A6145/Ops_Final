# Secrets guide

Ops never logs, prints, or stores provider keys in SQLite or repository files in plaintext.

## Order of lookup

1. Environment variable named by `api_key_env`.
2. OS keyring under service `ops`.
3. Encrypted local fallback.

## Store a key

```bash
ops keys set groq --from-env GROQ_API_KEY
```

If no `--from-env` is supplied and no configured env var is set, the CLI prompts with `getpass`.

## List and remove

```bash
ops keys list
ops keys remove groq
```

`keys list` prints only provider names and `SET`/`MISSING`.

## Encrypted fallback

If the OS keyring is unavailable, Ops uses Fernet with PBKDF2-HMAC-SHA256 and `390_000` iterations. Set a password before using fallback storage:

```bash
export OPS_KEYSTORE_PASSWORD='a-long-random-passphrase'
```

Files are written with mode `0600`:

- `.ops/keys/keystore.enc`
- `.ops/keys/keystore.index`

The keystore contains ciphertext only. The index contains provider names only.

## Redaction

`StructuredLogger` redacts fields whose names match key/token/password/secret/authorization/cookie and strips CR/LF from string values. Tests assert that a bearer token sent to the gateway does not appear in stderr logs.
