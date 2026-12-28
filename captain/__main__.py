from __future__ import annotations

import logging
import sys
import time

import discord

from .config import ConfigError, load
from .discord_bot import CaptainBot


def stop(message: str) -> None:
    """Explain the problem, then wait, so that an automatic restart doesn't hammer Discord."""
    logging.error("%s", message)
    time.sleep(60)
    sys.exit(1)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        settings = load()
    except ConfigError as error:
        return stop(str(error))
    logging.getLogger().setLevel(getattr(logging, settings.log_level, logging.INFO))
    try:
        CaptainBot(settings).run(settings.discord_token, log_handler=None)
    except discord.LoginFailure:
        stop("Discord refused the bot token. Reset it in the Developer Portal and paste the new one into DISCORD_TOKEN.")
    except discord.PrivilegedIntentsRequired:
        stop("Turn on 'Message Content Intent' on the Bot page of the Discord Developer Portal, then start this again.")
    except OSError as error:
        stop(f"Can't use the data folder {settings.data_dir}: {error}. Check that the storage is attached and writable.")


if __name__ == "__main__":
    main()
