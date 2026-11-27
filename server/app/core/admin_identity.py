import re


_USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9._-]{3,50}$")
_DISALLOWED_PASSWORDS = {"ADMIN", "PASSWORD", "CHANGE_ME", "REPLACE_ME"}


def normalize_admin_username(username: str) -> str:
    normalized = username.strip().lower()
    if not _USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError(
            "Administrator usernames must be 3-50 characters and contain only "
            "letters, numbers, periods, underscores, or hyphens."
        )
    return normalized


def validate_admin_password(password: str, username: str | None = None) -> None:
    if (
        len(password) < 16
        or password.strip().upper() in _DISALLOWED_PASSWORDS
        or (username is not None and password.casefold() == username.casefold())
    ):
        raise ValueError(
            "Administrator passwords must be unique, differ from the username, "
            "and contain at least 16 characters."
        )
