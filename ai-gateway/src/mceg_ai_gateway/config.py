"""Explicit gateway limits and prices; no credentials are written to disk."""

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class Pricing:
    """USD per million tokens, as configured at gateway startup."""

    input: Decimal = Decimal("0.75")
    cached_input: Decimal = Decimal("0.075")
    output: Decimal = Decimal("4.50")
    checked_on: str = "2026-11-29"

    def __post_init__(self):
        if any(not value.is_finite() or value < 0 for value in
               (self.input, self.cached_input, self.output)):
            raise ValueError("Prices must be finite nonnegative amounts.")
        if self.cached_input > self.input:
            raise ValueError("Cached input price cannot exceed the input price.")

    def public(self):
        return {"input": float(self.input), "cached_input": float(self.cached_input),
                "output": float(self.output), "checked_on": self.checked_on}


@dataclass(frozen=True)
class Config:
    ledger_path: Path
    viewer_path: Path
    api_key: str | None = field(default=None, repr=False)
    model: str = "gpt-5.4-mini"
    pricing: Pricing = field(default_factory=Pricing)
    port: int = 8765
    max_input_bytes: int = 512 * 1024
    max_output_tokens: int = 2048
    daily_budget_usd: Decimal = Decimal("1")
    monthly_budget_usd: Decimal = Decimal("5")
    session_seconds: int = 3600

    def __post_init__(self):
        if not 1 <= self.port <= 65535:
            raise ValueError("Port must be between 1 and 65535.")
        if not 1024 <= self.max_input_bytes <= 1024 * 1024:
            raise ValueError("Input limit must be between 1024 and 1048576 bytes.")
        if not 1 <= self.max_output_tokens <= 16384:
            raise ValueError("Output limit must be between 1 and 16384 tokens.")
        if any(not value.is_finite() or value <= 0 for value in
               (self.daily_budget_usd, self.monthly_budget_usd)):
            raise ValueError("Budgets must be finite positive amounts.")
        if not self.model or len(self.model) > 128 or self.session_seconds <= 0:
            raise ValueError("Invalid model or session lifetime.")

    @property
    def host(self):
        return f"127.0.0.1:{self.port}"

    @property
    def origin(self):
        return f"http://{self.host}"
