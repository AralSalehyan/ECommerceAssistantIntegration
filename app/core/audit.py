from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken

from app.core.errors import ImproperlyConfigured
from app.core.pii import mask_postal_for_audit


class AuditLogger:
    def __init__(self, settings):
        self._path = Path(settings.audit_log_path)
        self._mode = settings.audit_log_mode
        self._retention_days = int(settings.audit_retention_days)
        self._max_mb = int(settings.audit_max_mb)
        self._last_write_date: datetime.date | None = None
        self._fernet: Fernet | None = None

        if self._mode == "encrypted":
            raw_key = getattr(settings, "audit_encryption_key", "")
            if not raw_key:
                raise ImproperlyConfigured(
                    "AUDIT_ENCRYPTION_KEY is required when AUDIT_LOG_MODE=encrypted."
                )
            try:
                self._fernet = Fernet(raw_key.encode("utf-8"))
            except (ValueError, TypeError) as exc:
                raise ImproperlyConfigured(
                    "AUDIT_ENCRYPTION_KEY is invalid. Expected a Fernet key."
                ) from exc

    async def write(
        self,
        action_type: str,
        chat_id: int,
        order_number: str,
        raw_postal: str,
        city: str,
        result: Literal["SUCCESS", "FAIL"],
        reason_code: str = "",
    ) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        now = datetime.now(UTC)

        await self._rotate_if_needed(now)

        timestamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        postal_masked = mask_postal_for_audit(raw_postal)
        line = (
            f"[{timestamp}] {action_type} | chat_id={chat_id} | order={order_number} | "
            f"addr={city} {postal_masked} | status={result}"
        )
        if reason_code:
            line += f" | code={reason_code}"

        with self._path.open("a", encoding="utf-8") as f:
            if self._mode == "encrypted":
                if not self._fernet:
                    raise ImproperlyConfigured("Encrypted audit mode is misconfigured.")
                token = self._fernet.encrypt(line.encode("utf-8")).decode("utf-8")
                f.write(token + "\n")
            else:
                f.write(line + "\n")

        self._last_write_date = now.date()

    async def _rotate_if_needed(self, now: datetime) -> None:
        if not self._path.exists():
            return

        should_rotate = False
        if self._last_write_date and self._last_write_date != now.date():
            should_rotate = True

        max_bytes = self._max_mb * 1024 * 1024
        if os.path.getsize(self._path) > max_bytes:
            should_rotate = True

        if should_rotate:
            date_suffix = (self._last_write_date or now.date()).strftime("%Y-%m-%d")
            rotated = self._path.with_name(f"audit.{date_suffix}.log")
            if rotated.exists():
                idx = 1
                while True:
                    candidate = self._path.with_name(f"audit.{date_suffix}.{idx}.log")
                    if not candidate.exists():
                        rotated = candidate
                        break
                    idx += 1
            self._path.rename(rotated)

    async def purge_old_logs(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        threshold = datetime.now(UTC).date() - timedelta(days=self._retention_days)
        for file in self._path.parent.glob("audit.*.log"):
            if file.name == self._path.name:
                continue
            date_part = file.name.removeprefix("audit.").removesuffix(".log")
            date_part = date_part.split(".")[0]
            try:
                file_date = datetime.strptime(date_part, "%Y-%m-%d").date()
            except ValueError:
                continue
            if file_date < threshold:
                file.unlink(missing_ok=True)

    def decrypt_line(self, encrypted_line: str) -> str:
        if self._mode != "encrypted" or not self._fernet:
            raise ImproperlyConfigured("decrypt_line is only available in encrypted mode.")
        try:
            return self._fernet.decrypt(encrypted_line.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ImproperlyConfigured("Failed to decrypt audit line with configured key.") from exc
