"""Calls TripPilotAgent through InvokeAgentRuntime. See docs/ui-spec.md, "Calling the agent"."""

import json

from .reply import AgentReply


class AgentCoreBackend:
    def __init__(self, runtime_arn: str, region: str, client=None):
        if client is None:
            import boto3
            from botocore.config import Config

            # No retries: a retried request could make the agent hold a second booking.
            config = Config(region_name=region, connect_timeout=10, read_timeout=300,
                            retries={"total_max_attempts": 1})
            client = boto3.client("bedrock-agentcore", config=config)
        self._client = client
        self._arn = runtime_arn

    def send(self, prompt: str, traveler_id: str, session_id: str) -> AgentReply:
        payload = {"prompt": prompt, "actor_id": traveler_id, "session_id": session_id}
        resp = self._client.invoke_agent_runtime(
            agentRuntimeArn=self._arn,
            runtimeSessionId=session_id,
            payload=json.dumps(payload).encode("utf-8"),
            contentType="application/json",
            accept="application/json, text/event-stream",
        )
        return parse_reply(resp.get("contentType", ""), resp["response"].read())


class AppActions:
    """Trusted app actions: the approve and simulate buttons invoke the tools Lambda directly.

    The Lambda runs these only for direct invocations, never for Gateway calls, so the agent can't reach
    them (docs/mvp-plan.md, step 2). Until that Lambda change is deployed, they fail with a clear message.
    """

    def __init__(self, function_name: str, region: str, client=None):
        if client is None:
            import boto3
            from botocore.config import Config

            client = boto3.client("lambda", config=Config(region_name=region, retries={"total_max_attempts": 1}))
        self._client = client
        self._function = function_name

    def _invoke(self, action, **args):
        resp = self._client.invoke(FunctionName=self._function, InvocationType="RequestResponse",
                                   Payload=json.dumps({"app_action": action, **args}).encode("utf-8"))
        body = json.loads(resp["Payload"].read() or b"null")
        if resp.get("FunctionError"):
            raise RuntimeError(f"{self._function} doesn't support app actions yet (deploy step 2 of docs/mvp-plan.md). "
                               f"Lambda said: {(body or {}).get('errorMessage', resp['FunctionError'])}")
        return body

    def approve(self, booking_id, operation, flight_id="", flight_date="", manager_approved=False):
        return self._invoke("approve", booking_id=booking_id, operation=operation, flight_id=flight_id,
                            flight_date=flight_date, manager_approved=manager_approved)

    def simulate_disruption(self, booking_id, notice="same_day"):
        return self._invoke("simulate_disruption", booking_id=booking_id, notice=notice)


def parse_reply(content_type: str, body: bytes) -> AgentReply:
    """A structured reply ({"text", "tool_calls", "results"}) if the agent sends one, else text only."""
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
        if isinstance(data, str):
            data = json.loads(data) if data.lstrip().startswith("{") else data
    except json.JSONDecodeError:
        data = None
    if isinstance(data, dict) and "text" in data and ("tool_calls" in data or "results" in data):
        return AgentReply(text=str(data.get("text", "")), tool_calls=list(data.get("tool_calls") or []),
                          results=dict(data.get("results") or {}))
    return AgentReply(text=parse_response(content_type, body))


def parse_response(content_type: str, body: bytes) -> str:
    """Turn the agent's response body into Markdown text.

    main.py returns str(AgentResult), which BedrockAgentCoreApp sends as a JSON string. Streaming
    (text/event-stream) and Strands message objects are handled too, in case the agent changes.
    """
    text = body.decode("utf-8", errors="replace")
    if "text/event-stream" in (content_type or ""):
        chunks = []
        for line in text.splitlines():
            if not line.startswith("data:"):
                continue
            data = line[len("data:"):].strip()
            try:
                chunks.append(_text_from(json.loads(data), streaming=True))
            except json.JSONDecodeError:
                chunks.append(data)
        return "".join(chunks).strip()
    try:
        return _text_from(json.loads(text)).strip()
    except json.JSONDecodeError:
        return text.strip()


def _text_from(obj, streaming=False) -> str:
    if obj is None:
        return ""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, list):
        return "".join(_text_from(x, streaming) for x in obj)
    if isinstance(obj, dict):
        if isinstance(obj.get("text"), str):
            return obj["text"]
        if streaming:
            # Strands stream events carry text in "data"; other events (tool use, metadata) are skipped.
            return obj["data"] if isinstance(obj.get("data"), str) else ""
        for key in ("result", "response", "output", "message", "content"):
            if key in obj:
                return _text_from(obj[key])
        return json.dumps(obj, indent=2)
    return str(obj)
