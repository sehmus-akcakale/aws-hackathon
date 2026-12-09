"""Settings from environment variables. See docs/ui-spec.md, "Configuration"."""

import os
from dataclasses import dataclass
from pathlib import Path

BACKENDS = ("mock", "agentcore")

PARAMETER_PREFIX = "/app/workshop/trippilot"

REPO_DIR = Path(__file__).resolve().parents[2]
SEED_DIR = REPO_DIR / "future-vision-setup" / "trippilot-extracted"
# The shared backend code (trippilot_core) lives in the Lambda folder, so mock mode runs the same logic.
CORE_DIR = REPO_DIR / "AgentCoreProject" / "lambda_functions" / "trippilot"


@dataclass(frozen=True)
class Settings:
    backend: str
    runtime_arn: str
    region: str
    tools_function: str = "workshop-trippilot-tools"


def load_settings(env=None) -> Settings:
    env = os.environ if env is None else env
    backend = env.get("TRIPPILOT_BACKEND", "mock").strip().lower() or "mock"
    if backend not in BACKENDS:
        raise ValueError(f"TRIPPILOT_BACKEND must be one of {', '.join(BACKENDS)}, not {backend!r}")
    runtime_arn = env.get("TRIPPILOT_AGENT_RUNTIME_ARN", "").strip()
    if backend == "agentcore" and not runtime_arn:
        raise ValueError("TRIPPILOT_AGENT_RUNTIME_ARN is required when TRIPPILOT_BACKEND=agentcore")
    region = env.get("AWS_REGION") or env.get("AWS_DEFAULT_REGION") or "us-west-2"
    tools_function = env.get("TRIPPILOT_TOOLS_FUNCTION", "").strip() or "workshop-trippilot-tools"
    return Settings(backend=backend, runtime_arn=runtime_arn, region=region, tools_function=tools_function)
