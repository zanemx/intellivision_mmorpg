"""Prepare the local FujiNet SD directory for one player on one game server."""

import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


def prepare_profile(name: str, address: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("Profile names may contain letters, digits, underscores and hyphens")
    origin = urlsplit(address)
    if (origin.scheme not in {"http", "https"} or not origin.hostname
            or not re.fullmatch(r"[a-zA-Z0-9.-]+", origin.hostname)
            or origin.username is not None or origin.password is not None
            or origin.path not in {"", "/"} or origin.query or origin.fragment):
        raise ValueError("Use a server origin such as http://192.168.1.20:8000")
    port = origin.port if origin.port is not None else (443 if origin.scheme == "https" else 80)
    base_url = f"{origin.scheme}://{origin.hostname}:{port}".encode("ascii")
    if len(base_url) > 64:
        raise ValueError("The server address exceeds the FujiNet AppKey limit of 64 bytes")

    root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    sd = root / "intellivision-mmorpg/profiles" / name / f"{origin.scheme}_{origin.hostname}_{port}"
    keys = sd / "FujiNet"
    keys.mkdir(parents=True, exist_ok=True)
    # FujiNet reports both an absent file and a local read failure as an empty key.
    # Reject a damaged existing file before the ROM can start registration.
    try:
        with (keys / "494d0101.key").open("rb") as source:
            if not re.fullmatch(rb"[a-f0-9]{32}", source.read(33)):
                raise ValueError("Invalid saved player credential in " + str(keys))
    except FileNotFoundError:
        pass
    # Publish the whole origin at once even if two launchers start together.
    with NamedTemporaryFile(dir=keys, delete=False) as pending:
        pending.write(base_url)
    Path(pending.name).replace(keys / "494d0102.key")
    return sd.resolve()


if __name__ == "__main__":
    try:
        print(prepare_profile(*sys.argv[1:]))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
