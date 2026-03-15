# Encrypted Audit Mode

`AUDIT_LOG_MODE=encrypted` is implemented with Fernet symmetric encryption.

Configuration:

- `AUDIT_ENCRYPTION_KEY` must be a valid Fernet key.
- Generate one with:
  - `uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

Runtime behavior:

- Each audit log line is encrypted before write.
- Rotation and retention behave the same as masked mode.
- `AuditLogger.decrypt_line(...)` is available for controlled test/debug flows.

Production note:

- For stricter production security, move key management to KMS/HSM and rotate keys per policy.
