"""Run a built unifi2mqtt against a local HTTPS fixture and restart Mosquitto twice."""

import json
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "Tests/UnifiLibraryTests/Resources"
HOST = "127.0.0.1"
DEVICE = json.loads((FIXTURES / "OldDevice.normal.json").read_text())
DEVICE["network_table"] = [{"name": "test", "ip_subnet": "172.16.0.0/16"}]
CLIENTS = (FIXTURES / "UnifiClientsResponse.normal.json").read_bytes()


class Controller(BaseHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except (ConnectionResetError, BrokenPipeError):
            # Cancelling the poller can interrupt an in-flight fixture request.
            pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.endswith("/stat/device"):
            device = DEVICE
            if self.server.fail_publish.is_set():
                # MQTT rejects wildcard characters in a publish topic locally.
                # The close watcher must exit even though the broker is healthy.
                self.server.fail_publish.clear()
                device = dict(DEVICE, name="invalid+topic")
            body = json.dumps({"meta": {"rc": "ok"}, "data": [device]}).encode()
        elif path.endswith("/clients"):
            body = CLIENTS
        elif path.endswith("/devices"):
            body = b'{"offset":0,"limit":200,"count":0,"totalCount":0,"data":[]}'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def run(binary, tmp, stack):
    cert, key = tmp / "cert.pem", tmp / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-subj", "/CN=localhost", "-days", "1", "-keyout", key, "-out", cert],
                   check=True, stderr=subprocess.PIPE)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    server = stack.enter_context(ThreadingHTTPServer((HOST, 0), Controller))
    server.fail_publish = threading.Event()
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)

    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = str(sock.getsockname()[1])
    config = tmp / "mosquitto.conf"
    config.write_text(f"listener {port} {HOST}\nallow_anonymous true\npersistence false\n")
    bridge = None
    for attempt in range(3):
        broker = subprocess.Popen(["mosquitto", "-c", config], stderr=subprocess.PIPE)
        stack.callback(stop, broker)
        for _ in range(100):
            if broker.poll() is not None:
                raise RuntimeError(broker.stderr.read().decode())
            try:
                with socket.create_connection((HOST, int(port)), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.03)
        else:
            raise TimeoutError("local broker startup")

        sub = subprocess.Popen(["mosquitto_sub", "-h", HOST, "-p", port, "-R", "-C", "1",
                                "-t", "test/hostsbynetwork/+/172.16.1.1"], stdout=subprocess.PIPE)
        stack.callback(stop, sub)
        if bridge is None:
            # Unchanged clients would normally be suppressed for two minutes.
            bridge = subprocess.Popen([
                binary, "--mqtt-hostname", HOST, "--mqtt-port", port, "--basetopic", "test/",
                "--unifi-hostname", f"{HOST}:{server.server_port}", "--unifi-site-id", "test",
                "--unifi-api-key", "fixture", "--request-interval", "0.5",
                "--maximum-emit-interval", "120", "--log-level", "notice",
            ])
            stack.callback(stop, bridge)
        try:
            data, _ = sub.communicate(timeout=16)
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(f"No fresh client on broker start {attempt + 1}") from error
        if server.fail_publish.is_set():
            raise RuntimeError("expected a fresh device poll after reconnect")
        if sub.returncode or bridge.poll() is not None or json.loads(data)["name"] != "hosta":
            raise RuntimeError("missing fresh client publication")
        print(f"Broker {attempt + 1}: fresh client received from PID {bridge.pid}", flush=True)
        if attempt == 2:
            return
        stop(broker)
        if attempt == 0:
            server.fail_publish.set()
        else:
            time.sleep(7)  # Keep the broker unavailable through the first retry.


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        run(sys.argv[1] if len(sys.argv) > 1 else ROOT / ".build/debug/unifi2mqtt",
            Path(directory), stack)
