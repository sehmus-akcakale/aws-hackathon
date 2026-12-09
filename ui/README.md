# TripPilot web UI

A Streamlit app for planning a trip with `TripPilotAgent`. What it does and why is in [docs/ui-spec.md](../docs/ui-spec.md).

## Run it

You need Python 3.10 or later.

```zsh
cd ui
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Open http://localhost:8501. The app starts in mock mode. Mock mode answers from the seed data in `future-vision-setup/trippilot-extracted/` and needs no AWS access.

To try the demo scenario: keep traveller TRV-01, tick "Refundable flight", press **Plan trip**, then type "Hold the recommended options" and press **Yes, please confirm this booking**.

## Run it against the deployed agent

Load the workshop credentials and the Zscaler CA bundle first, as described in [docs/aws-environment.md](../docs/aws-environment.md). Then:

```zsh
cd ui
export TRIPPILOT_BACKEND=agentcore
export TRIPPILOT_AGENT_RUNTIME_ARN="arn:aws:bedrock-agentcore:us-west-2:<account>:runtime/<runtime-id>"
.venv/bin/streamlit run app.py
```

Take the runtime ARN from the `agentcore deploy` output, or from the AgentCore Runtime page in the console. The credentials must be for the account the agent is deployed in. They need `bedrock-agentcore:InvokeAgentRuntime`, `ssm:GetParameter` on `/app/workshop/trippilot/*`, and `dynamodb:GetItem` on the four TripPilot tables.

## Tests

```zsh
cd ui
.venv/bin/python -m unittest discover -s tests -v
```

The tests cover the prompts, the response parser, the mock scenario (USD 1,562.60) and the full page flow, using Streamlit's `AppTest`.

## Files

| File | Purpose |
| - | - |
| `app.py` | The page: sidebar, chat and itinerary panel |
| `trippilot_ui/agentcore.py` | `InvokeAgentRuntime` call and response parsing |
| `trippilot_ui/data.py` | DynamoDB reads, and the seed data for mock mode |
| `trippilot_ui/mock.py` | The mock agent |
| `trippilot_ui/prompts.py` | The trip request text, the traveller line and booking ID matching |
| `trippilot_ui/config.py` | Settings from environment variables |
