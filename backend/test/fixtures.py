import json
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from .mcp_fixture import RESULT


class FixtureServer(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), FixtureHandler)
        self.turns = deque()
        self.requests = []
        self.thread = Thread(target=self.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.shutdown()
        self.server_close()
        self.thread.join()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}"

    def tool(self, name, arguments):
        self.turns.append({"type": "tool_use", "id": f"toolu_{name}", "name": name, "input": arguments})

    def reply(self, text):
        self.turns.append({"type": "text", "text": text})


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _write(self, status, media_type, body=b""):
        self.send_response(status)
        self.send_header("Content-Type", media_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._write(405, "text/plain")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/mcp":
            self._mcp(body)
        elif self.path == "/v1/messages":
            self._model(body)
        else:
            self._write(404, "text/plain")

    def _mcp(self, request):
        if "id" not in request:
            self._write(202, "application/json")
            return
        results = {
            "initialize": {
                "protocolVersion": request.get("params", {}).get("protocolVersion"),
                "serverInfo": {"name": "inventory-fixture", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
            "tools/list": {"tools": [{
                "name": "lookup", "description": "Sample inventory count.",
                "inputSchema": {"type": "object", "properties": {}},
            }]},
            "tools/call": {"content": [{"type": "text", "text": RESULT}]},
        }
        payload = {"jsonrpc": "2.0", "id": request["id"]}
        if request["method"] in results:
            payload["result"] = results[request["method"]]
        else:
            payload["error"] = {"code": -32601, "message": "Method not found"}
        self._write(200, "application/json", json.dumps(payload).encode())

    def _model(self, request):
        self.server.requests.append(request)
        if not self.server.turns:
            self._write(400, "application/json", b'{"error":{"message":"Unexpected model request"}}')
            return
        block = self.server.turns.popleft()
        is_tool = block["type"] == "tool_use"
        usage = {"input_tokens": 40, "output_tokens": 15}
        start = {**block, "input": {}} if is_tool else {"type": "text", "text": ""}
        delta = (
            {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
            if is_tool else {"type": "text_delta", "text": block["text"]}
        )
        events = [
            {"type": "message_start", "message": {
                "id": "msg_test", "type": "message", "role": "assistant", "model": request["model"],
                "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage,
            }},
            {"type": "content_block_start", "index": 0, "content_block": start},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {
                "stop_reason": "tool_use" if is_tool else "end_turn", "stop_sequence": None,
            }, "usage": usage},
            {"type": "message_stop"},
        ]
        data = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events)
        self._write(200, "text/event-stream", data.encode())
