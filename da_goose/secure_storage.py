"""Windows DPAPI-backed secret storage helpers.

The Gemini API key is encrypted with the current Windows user's DPAPI key and
stored in ``config.json`` as a base64 token prefixed with ``dpapi:``.  No
plaintext key is written by the app.

On non-Windows developer machines (or if DPAPI is unavailable) a clearly marked
``plain:`` fallback is used so imports and tests keep working; the shipped app
is Windows-only.
"""

from __future__ import annotations

import base64
import ctypes
import logging
import sys

log = logging.getLogger("da_goose.secure_storage")

DPAPI_PREFIX = "dpapi:"
PLAIN_PREFIX = "plain:"

_CRYPTPROTECT_UI_FORBIDDEN = 0x01


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_ulong),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def _dpapi_available() -> bool:
    return sys.platform == "win32"


def _protect_dpapi(data: bytes) -> bytes | None:
    if not _dpapi_available():
        return None
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
        blob_out = _DataBlob()
        ok = crypt32.CryptProtectData(
            ctypes.byref(blob_in),
            "Da Goose Companion API key",
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(blob_out),
        )
        if not ok:
            return None
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            kernel32.LocalFree(blob_out.pbData)
    except Exception:
        log.debug("DPAPI protect failed", exc_info=True)
        return None


def _unprotect_dpapi(data: bytes) -> bytes | None:
    if not _dpapi_available():
        return None
    try:
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        buf = ctypes.create_string_buffer(data, len(data))
        blob_in = _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
        blob_out = _DataBlob()
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(blob_in),
            None,
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(blob_out),
        )
        if not ok:
            return None
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            kernel32.LocalFree(blob_out.pbData)
    except Exception:
        log.debug("DPAPI unprotect failed", exc_info=True)
        return None


def protect_secret(value: str) -> str:
    """Encrypt ``value`` for storage in config.json.

    Returns an empty string for empty input.  Never raises.
    """
    if not value:
        return ""
    raw = value.encode("utf-8")
    protected = _protect_dpapi(raw)
    if protected is not None:
        return DPAPI_PREFIX + base64.b64encode(protected).decode("ascii")
    # Non-Windows / DPAPI failure fallback.  The app targets Windows and the
    # settings UI explains that DPAPI is used there.
    return PLAIN_PREFIX + base64.b64encode(raw).decode("ascii")


def unprotect_secret(token: str) -> str:
    """Decrypt a token produced by :func:`protect_secret`.  Never raises."""
    if not token:
        return ""
    try:
        if token.startswith(DPAPI_PREFIX):
            raw = base64.b64decode(token[len(DPAPI_PREFIX):])
            plain = _unprotect_dpapi(raw)
            if plain is None:
                log.warning("Could not decrypt stored API key with Windows DPAPI")
                return ""
            return plain.decode("utf-8")
        if token.startswith(PLAIN_PREFIX):
            return base64.b64decode(token[len(PLAIN_PREFIX):]).decode("utf-8")
        # Legacy value stored in plaintext (migrated by ConfigManager).
        return token
    except Exception:
        log.warning("Stored API key token is invalid", exc_info=True)
        return ""
