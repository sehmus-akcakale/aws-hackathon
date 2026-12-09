"""Settings from environment variables. See docs/ui-spec.md, "Configuration"."""

import os
from dataclasses import dataclass
from pathlib import Path

BACKENDS = ("mock", "agentcore")

# The demo selector in the sidebar. These are the four seeded workshop travellers.
TRAVELER_IDS = ("TRV-01", "TRV-02", "TRV-03", "TRV-04")

PARAMETER_PREFIX = "/app/workshop/trippilot"

SEED_DIR = Path(__file__).resolve().parents[2] / "future-vision-setup" / "trippilot-extracted"


@dataclass(frozen=True)
class Settings:
    backend: str
    runtime_arn: str
    region: str


def load_settings(env=None) -> Settings:
    env = os.environ if env is None else env
    backend = env.get("TRIPPILOT_BACKEND", "mock").strip().lower() or "mock"
    if backend not in BACKENDS:
        raise ValueError(f"TRIPPILOT_BACKEND must be one of {', '.join(BACKENDS)}, not {backend!r}")
    runtime_arn = env.get("TRIPPILOT_AGENT_RUNTIME_ARN", "").strip()
    if backend == "agentcore" and not runtime_arn:
        raise ValueError("TRIPPILOT_AGENT_RUNTIME_ARN is required when TRIPPILOT_BACKEND=agentcore")
    region = env.get("AWS_REGION") or env.get("AWS_DEFAULT_REGION") or "us-west-2"
    return Settings(backend=backend, runtime_arn=runtime_arn, region=region)
