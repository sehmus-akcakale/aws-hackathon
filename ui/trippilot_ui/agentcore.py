"""Calls TripPilotAgent through InvokeAgentRuntime. See docs/ui-spec.md, "Calling the agent"."""

import json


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

    def send(self, prompt: str, traveler_id: str, session_id: str) -> str:
        payload = {"prompt": prompt, "actor_id": traveler_id, "session_id": session_id}
        resp = self._client.invoke_agent_runtime(
            agentRuntimeArn=self._arn,
            runtimeSessionId=session_id,
            payload=json.dumps(payload).encode("utf-8"),
            contentType="application/json",
            accept="application/json, text/event-stream",
        )
        return parse_response(resp.get("contentType", ""), resp["response"].read())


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
