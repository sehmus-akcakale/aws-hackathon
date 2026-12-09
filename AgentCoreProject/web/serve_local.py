"""Run the TripPilot web app on this laptop (the workshop forbids public Lambda Function URLs).

It serves the same app.py handler the Lambda would run, translating HTTP requests into the Function
URL event format. AWS access uses the credentials in this shell.

  python AgentCoreProject/web/serve_local.py            # http://127.0.0.1:8765
Environment: AGENT_RUNTIME_ARN (optional; looked up by name when unset), AWS credentials for us-west-2.
"""
import base64
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "lambda_functions" / "trippilot")]
os.environ.setdefault("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "us-west-2"))

import boto3  # noqa: E402


def runtime_arn():
    ctl = boto3.client("bedrock-agentcore-control", region_name=os.environ["AWS_REGION"])
    for r in ctl.list_agent_runtimes().get("agentRuntimes", []):
        if r["agentRuntimeName"].endswith("TripPilotAgent"):
            return r["agentRuntimeArn"]
    raise SystemExit("TripPilotAgent runtime not found: deploy it with `agentcore deploy` first")


if not os.environ.get("AGENT_RUNTIME_ARN"):
    os.environ["AGENT_RUNTIME_ARN"] = runtime_arn()

import app  # noqa: E402

LOCAL_KEY = app._param("web-access-key", "")   # this server is local and trusted, so it adds the key


class Handler(BaseHTTPRequestHandler):
    def _run(self, method):
        url = urlsplit(self.path)
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length).decode() if length else ""
        event = {"requestContext": {"http": {"method": method}}, "rawPath": url.path,
                 "queryStringParameters": dict(parse_qsl(url.query)) or None, "body": body,
                 "headers": {"x-demo-key": LOCAL_KEY}, "isBase64Encoded": False}
        out = app.handler(event, None)
        data = out.get("body", "")
        data = base64.b64decode(data) if out.get("isBase64Encoded") else str(data).encode()
        self.send_response(out.get("statusCode", 200))
        for k, v in (out.get("headers") or {}).items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._run("GET")

    def do_POST(self):
        self._run("POST")

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    print(f"TripPilot on http://127.0.0.1:{port}  (runtime {os.environ['AGENT_RUNTIME_ARN'].split('/')[-1]})")
    print(json.dumps({"traveler": app.TRAVELER_ID}))
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
