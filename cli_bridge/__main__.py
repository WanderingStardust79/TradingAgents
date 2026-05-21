"""Entry point — `python -m cli_bridge` starts the server on :8765."""
from __future__ import annotations

import logging
import os

import uvicorn


def main():
    logging.basicConfig(
        level=os.environ.get("CLI_BRIDGE_LOG_LEVEL", "INFO"),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    port = int(os.environ.get("CLI_BRIDGE_PORT", "8765"))
    host = os.environ.get("CLI_BRIDGE_HOST", "127.0.0.1")

    # Note: we import the app inside main() so the module-level imports don't
    # block when this file is imported for non-server purposes.
    uvicorn.run(
        "cli_bridge.server:app",
        host=host,
        port=port,
        reload=False,
        log_level=os.environ.get("CLI_BRIDGE_LOG_LEVEL", "info").lower(),
    )


if __name__ == "__main__":
    main()
