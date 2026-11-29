"""Launch the optional local gateway without importing MCEG Core."""

import argparse
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
import sqlite3

import uvicorn

from .config import Config, Pricing
from .server import create_app


def parser():
    result = argparse.ArgumentParser(description="Run the optional local MCEG AI viewer.")
    result.add_argument("--port", type=int, default=8765)
    result.add_argument("--model", default="gpt-5.4-mini")
    result.add_argument("--daily-budget", default="1", metavar="USD")
    result.add_argument("--monthly-budget", default="5", metavar="USD")
    result.add_argument("--max-output-tokens", type=int, default=2048)
    result.add_argument("--max-input-bytes", type=int, default=512 * 1024)
    result.add_argument("--input-price", metavar="USD_PER_MILLION")
    result.add_argument("--cached-input-price", metavar="USD_PER_MILLION")
    result.add_argument("--output-price", metavar="USD_PER_MILLION")
    result.add_argument("--ledger", type=Path,
                        default=Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
                        / "mceg-ai-gateway/usage.sqlite3")
    return result


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    prices = (args.input_price, args.cached_input_price, args.output_price)
    if (any(value is not None for value in prices) and not all(value is not None for value in prices)
            or args.model != "gpt-5.4-mini" and not all(value is not None for value in prices)):
        cli.error("Specify all three token prices when changing the model or overriding pricing.")
    try:
        pricing = (Pricing(*(Decimal(value) for value in prices), checked_on="user-configured")
                   if all(value is not None for value in prices) else Pricing())
        config = Config(
            api_key=os.environ.get("OPENAI_API_KEY") or None,
            ledger_path=args.ledger,
            viewer_path=Path(__file__).parent / "_viewer",
            model=args.model, pricing=pricing, port=args.port,
            max_input_bytes=args.max_input_bytes, max_output_tokens=args.max_output_tokens,
            daily_budget_usd=Decimal(args.daily_budget), monthly_budget_usd=Decimal(args.monthly_budget),
        )
        app = create_app(config)
    except (ValueError, InvalidOperation):
        cli.error("Invalid configuration or missing packaged viewer. See the gateway README.")
    except sqlite3.OperationalError:
        cli.error("Cannot open the usage ledger; another gateway may already own it.")
    pairing = f"{config.origin}/#bootstrap={app.state.bootstrap_code}"
    print("MCEG AI Gateway: local viewer only; stop with Ctrl+C.")
    if not config.api_key:
        print("OPENAI_API_KEY is absent. The viewer works, but AI requests are disabled.")
    # The fragment is not sent in HTTP requests. No server access logs are kept.
    print("Open this one-use local pairing URL (expires in 10 minutes):")
    print(pairing)
    uvicorn.run(app, host="127.0.0.1", port=config.port, workers=1,
                access_log=False, log_level="warning", timeout_keep_alive=5,
                timeout_graceful_shutdown=65, limit_concurrency=16,
                h11_max_incomplete_event_size=16384)


if __name__ == "__main__":
    main()
