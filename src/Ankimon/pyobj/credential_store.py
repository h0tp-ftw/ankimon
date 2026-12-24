"""OS password stores for the updater. Never pass a token on the command line."""

import ctypes
import subprocess
import sys


_SERVICE = "Ankimon GitHub updates"


class StoreError(OSError):
    """The password store refused. The text never contains the token, so it can
    be logged and shown."""


def credential(account, value=None):
    """Read (None), save (token) or remove ("") a token.

    Save under a new account each time: see ``_keychain``.
    """
    if sys.platform == "darwin":
        return _keychain(account, value)
    if sys.platform == "win32":
        return _credential_manager(account, value)
    if sys.platform.startswith("linux"):
        return _secret_service(account, value)
    raise StoreError("no system password store")


def _keychain(account, value):
    # Use the login keychain, including when Anki runs outside an app bundle.
    security = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")

    def check(status):
        if status:
            raise StoreError(f"Keychain error {status}")

    service = _SERVICE.encode()
    account = account.encode()
    key = (None, len(service), service, len(account), account)
    if value:
        # Never change an entry that exists. macOS would accept that, but keep
        # the entry for the program that made it, so after a move to another
        # build of Anki the new token could not be read either.
        raw = value.encode()
        check(security.SecKeychainAddGenericPassword(*key, len(raw), raw, None))
        return
    item = ctypes.c_void_p()
    size = ctypes.c_uint32()
    data = ctypes.c_void_p()
    # Ask for the token only to read it: that is what macOS can refuse.
    status = security.SecKeychainFindGenericPassword(
        *key,
        ctypes.byref(size) if value is None else None,
        ctypes.byref(data) if value is None else None,
        ctypes.byref(item),
    )
    if status == -25300:  # errSecItemNotFound
        return ""
    check(status)
    try:
        if value is None:
            return ctypes.string_at(data, size.value).decode()
        check(security.SecKeychainItemDelete(item))
    finally:
        if data:
            security.SecKeychainItemFreeContent(None, data)
        security.CFRelease(item)


def _credential_manager(account, value):
    from ctypes import wintypes

    class Credential(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.c_void_p),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    api = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
    target = f"{_SERVICE}/{account}"
    generic = 1  # CRED_TYPE_GENERIC
    if value is None:
        entry = ctypes.POINTER(Credential)()
        ok = api.CredReadW(target, generic, 0, ctypes.byref(entry))
        if ok:
            try:
                return ctypes.string_at(
                    entry.contents.CredentialBlob, entry.contents.CredentialBlobSize
                ).decode()
            finally:
                api.CredFree(entry)
    elif value:
        blob = ctypes.create_string_buffer(value.encode())
        entry = Credential(
            Type=generic,
            TargetName=target,
            UserName="Ankimon",
            CredentialBlob=ctypes.addressof(blob),
            CredentialBlobSize=len(blob) - 1,
            Persist=2,  # CRED_PERSIST_LOCAL_MACHINE
        )
        ok = api.CredWriteW(ctypes.byref(entry), 0)
    else:
        ok = api.CredDeleteW(target, generic, 0)
    if not ok:
        error = ctypes.get_last_error()
        if not value and error == 1168:  # ERROR_NOT_FOUND
            return ""
        raise StoreError(f"Credential Manager error {error}")


def _secret_service(account, value):
    if value is None:
        args = ["lookup"]
    elif value:
        args = ["store", f"--label={_SERVICE}"]
    else:
        args = ["clear"]
    result = subprocess.run(
        ["/usr/bin/secret-tool", *args, "service", _SERVICE, "account", account],
        input=(value or "").encode(),
        capture_output=True,
        timeout=15,
    )
    if result.returncode and (value or result.stderr):
        raise StoreError(f"Secret Service error {result.returncode}")
    if value is None:
        return result.stdout.decode().strip()
