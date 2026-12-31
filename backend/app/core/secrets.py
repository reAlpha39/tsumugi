"""API keys live only in the OS keyring, never in settings.json.

Each key is stored together with the base_url it was entered for and is returned only to a runner
with exactly that base_url. Windows Credential Manager matches names case-insensitively and can hand
back another entry's value, so the name alone must never decide who receives a key."""

import json

import keyring
from keyring.errors import PasswordDeleteError

SERVICE = "GameTranslator"  # the app's old name: a new one would lose every saved key


def set_key(runner: str, base_url: str, key: str) -> None:
    keyring.set_password(SERVICE, runner, json.dumps({"base_url": base_url, "key": key}))


def get_key(runner: str, base_url: str) -> str | None:
    raw = keyring.get_password(SERVICE, runner)
    if raw is None:
        return None
    try:
        stored = json.loads(raw)
        if stored["base_url"] == base_url and isinstance(stored["key"], str):
            return stored["key"]
    except (ValueError, KeyError, TypeError):
        pass  # a legacy or foreign value is no key
    return None


def delete_key(runner: str) -> None:
    try:
        keyring.delete_password(SERVICE, runner)
    except PasswordDeleteError:
        pass  # already absent
