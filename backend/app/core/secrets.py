"""API keys live only in the OS keyring, never in settings.json."""

import keyring
from keyring.errors import PasswordDeleteError

SERVICE = "GameTranslator"


def set_key(runner: str, key: str) -> None:
    keyring.set_password(SERVICE, runner, key)


def get_key(runner: str) -> str | None:
    return keyring.get_password(SERVICE, runner)


def delete_key(runner: str) -> None:
    try:
        keyring.delete_password(SERVICE, runner)
    except PasswordDeleteError:
        pass  # already absent
