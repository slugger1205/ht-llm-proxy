"""Runs the gateway: python -m llm_gateway --config /path/to/config.json"""

from __future__ import annotations

import argparse
import logging
import logging.handlers
import sys

from aiohttp import web

from . import __version__
from .app import build_app
from .config import ConfigError, load


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="llm_gateway", description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--check", action="store_true", help="validate the config and exit")
    args = parser.parse_args(argv)
    try:
        config = load(args.config)
    except (OSError, ValueError, ConfigError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    if args.check:
        print(f"config ok: {len(config.profiles)} profile(s), listening on "
              f"{config.listen_host}:{config.listen_port}")
        return 0

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    requests = logging.getLogger("llm_gateway.requests")
    requests.propagate = False
    if config.log_file:
        handler = logging.handlers.TimedRotatingFileHandler(
            config.log_file, when="midnight", backupCount=config.log_days, encoding="utf-8"
        )
    else:
        handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    requests.addHandler(handler)
    requests.setLevel(logging.INFO)

    logging.getLogger("llm_gateway").info(
        "llm-gateway %s on %s:%s -> %s", __version__, config.listen_host, config.listen_port, config.upstream
    )
    web.run_app(build_app(config), host=config.listen_host, port=config.listen_port,
                access_log=None, print=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
