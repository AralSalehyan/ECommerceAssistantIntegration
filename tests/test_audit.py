from pathlib import Path

from cryptography.fernet import Fernet

from app.core.audit import AuditLogger


class SettingsStub:
    def __init__(self, path: str, mode: str = "masked", key: str = ""):
        self.audit_log_path = path
        self.audit_log_mode = mode
        self.audit_encryption_key = key
        self.audit_retention_days = 1
        self.audit_max_mb = 1


async def test_audit_write_format(tmp_path: Path):
    path = tmp_path / "audit.log"
    logger = AuditLogger(SettingsStub(str(path)))
    await logger.write(
        action_type="AddressUpdate",
        chat_id=123,
        order_number="#1001",
        raw_postal="80331",
        city="Munchen",
        result="SUCCESS",
    )
    text = path.read_text(encoding="utf-8")
    assert "AddressUpdate" in text
    assert "Munchen ****331" in text


async def test_audit_write_encrypted(tmp_path: Path):
    path = tmp_path / "audit.log"
    key = Fernet.generate_key().decode("utf-8")
    logger = AuditLogger(SettingsStub(str(path), mode="encrypted", key=key))
    await logger.write(
        action_type="AddressUpdate",
        chat_id=123,
        order_number="#1001",
        raw_postal="80331",
        city="Munchen",
        result="SUCCESS",
    )
    encrypted_line = path.read_text(encoding="utf-8").strip()
    assert "AddressUpdate" not in encrypted_line
    decrypted = logger.decrypt_line(encrypted_line)
    assert "AddressUpdate" in decrypted
    assert "Munchen ****331" in decrypted


async def test_audit_purge_old(tmp_path: Path):
    path = tmp_path / "audit.log"
    logger = AuditLogger(SettingsStub(str(path)))
    old = tmp_path / "audit.2000-01-01.log"
    old.write_text("x", encoding="utf-8")
    await logger.purge_old_logs()
    assert not old.exists()
