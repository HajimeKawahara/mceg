"""Launch the optional local gateway without importing MCEG Core."""

import argparse
from dataclasses import replace
from decimal import Decimal, InvalidOperation
import getpass
from importlib.metadata import version
import os
from pathlib import Path
import sqlite3
import sys
import warnings

import uvicorn

from .config import Config, Pricing
from .server import create_app


def parser(*, viewer=False):
    result = argparse.ArgumentParser(description="Run the local MCEG Viewer for any Graph JSON file.",
                                     formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    result.add_argument("--version", action="version", version=f"%(prog)s {version('mceg-ai-gateway')}")
    result.add_argument("--no-ai", action="store_true", help="Disable AI, including any environment API key.")
    result.add_argument("--port", type=int, default=8765, help="Local port; binds only to 127.0.0.1.")
    result.add_argument("--model", default="gpt-5.4-mini", help="OpenAI model; other models require all three prices.")
    result.add_argument("--daily-budget", default="1", metavar="USD", help="Daily estimated spending limit.")
    result.add_argument("--monthly-budget", default="5", metavar="USD", help="Monthly estimated spending limit.")
    result.add_argument("--max-output-tokens", type=int, default=16384 if viewer else 2048,
                        help="Output allowance, including reasoning, for questions and translations.")
    result.add_argument("--max-input-bytes", type=int, default=512 * 1024)
    result.add_argument("--input-price", metavar="USD_PER_MILLION")
    result.add_argument("--cached-input-price", metavar="USD_PER_MILLION")
    result.add_argument("--output-price", metavar="USD_PER_MILLION")
    result.add_argument("--ledger", type=Path,
                        default=Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
                        / "mceg-ai-gateway/usage.sqlite3")
    return result


def main(argv=None, *, viewer=False):
    cli = parser(viewer=viewer)
    args = cli.parse_args(argv)
    prices = (args.input_price, args.cached_input_price, args.output_price)
    if (any(value is not None for value in prices) and not all(value is not None for value in prices)
            or args.model != "gpt-5.4-mini" and not all(value is not None for value in prices)):
        cli.error("Specify all three token prices when changing the model or overriding pricing.")
    try:
        pricing = (Pricing(*(Decimal(value) for value in prices), checked_on="user-configured")
                   if all(value is not None for value in prices) else Pricing())
        config = Config(
            api_key=None if args.no_ai else os.environ.get("OPENAI_API_KEY") or None,
            ledger_path=args.ledger,
            viewer_path=Path(__file__).parent / "_viewer",
            model=args.model, pricing=pricing, port=args.port,
            max_input_bytes=args.max_input_bytes, max_output_tokens=args.max_output_tokens,
            daily_budget_usd=Decimal(args.daily_budget), monthly_budget_usd=Decimal(args.monthly_budget),
        )
        if viewer and not args.no_ai and not config.api_key and sys.stdin.isatty():
            # Never fall back to echoing a key or store it in the environment.
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    key = getpass.getpass("OpenAI API key (hidden; Enter for viewing without AI): ").strip()
            except getpass.GetPassWarning:
                cli.error("Cannot hide API key input. Set OPENAI_API_KEY or use --no-ai.")
            except (EOFError, KeyboardInterrupt):
                cli.exit(1, "Startup cancelled.\n")
            config = replace(config, api_key=key or None)
        app = create_app(config)
    except (ValueError, InvalidOperation):
        cli.error("Invalid configuration or missing packaged viewer. See the gateway README.")
    except sqlite3.OperationalError:
        cli.error("Cannot open the usage ledger; another gateway may already own it.")
    pairing = f"{config.origin}/#bootstrap={app.state.bootstrap_code}"
    print("MCEG AI Gateway: local viewer only; stop with Ctrl+C.")
    if not config.api_key:
        print("AI requests are disabled. Graph viewing and HTML export remain available.")
    print('Choose "Open graph JSON" in the viewer to load any MCEG graph. No AI request is sent at startup.')
    # The fragment is not sent in HTTP requests. No server access logs are kept.
    print("Open this one-use local pairing URL (expires in 10 minutes):")
    print(pairing)
    uvicorn.run(app, host="127.0.0.1", port=config.port, workers=1,
                access_log=False, log_level="warning", timeout_keep_alive=5,
                timeout_graceful_shutdown=65, limit_concurrency=16,
                h11_max_incomplete_event_size=16384)


def viewer_main(argv=None):
    """User-facing launcher with enough output allowance for whole readings."""
    main(argv, viewer=True)


if __name__ == "__main__":
    main()
