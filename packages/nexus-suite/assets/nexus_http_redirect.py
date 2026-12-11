"""HTTP navigation-only redirect on the selected private IPv4 LAN.

No credentials, cookies, static content, request proxying or arbitrary Location.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import module_from_spec, spec_from_file_location
import ipaddress
import json
from pathlib import Path
import subprocess
import threading
from urllib.parse import urlsplit

POLICY_MODULE = "/usr/lib/nexus-auth/nexus_lan.py"
CONFIG = Path("/etc/nexus-auth/config.json")
MAX_CLIENTS = 16


def redirect_target(policy, port, host, path, method, names=()):
    address = str(ipaddress.IPv4Address(policy["address"]))
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid HTTPS port")
    targets = {name: name for name in (address, *names)}
    targets.update({name + ":80": name for name in (address, *names)})
    destination = targets.get(host.lower())
    if destination is None:
        return None
    if method not in ("GET", "HEAD") or not path.startswith("/") or path.startswith("//"):
        return None
    parsed = urlsplit(path)
    if parsed.scheme or parsed.netloc or parsed.fragment:
        return None
    if parsed.path in ("/", "/download", "/download/"):
        target_path = "/download/"
    elif parsed.path in ("/console", "/console/"):
        target_path = "/console/"
    else:
        return None
    return f"https://{destination}:{port}{target_path}"


def load_policy():
    spec = spec_from_file_location("_nexus_redirect_lan", POLICY_MODULE)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_server(module, policy, port, *, http_port=80):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            # Do not persist raw URL, query, headers or credentials.
            pass

        def reply(self, method):
            target = None
            try:
                if (module.management_peer_allowed(policy, self.client_address[0]) and
                        module.read_policy() == policy):
                    target = redirect_target(policy, port, self.headers.get("Host", ""), self.path, method, module.hostname_aliases())
            except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
                pass
            self.send_response(303 if target else 403)
            if target:
                self.send_header("Location", target)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

        def do_GET(self):
            self.reply("GET")

        def do_HEAD(self):
            self.reply("HEAD")

        def do_POST(self):
            self.reply("POST")

        do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_POST

    class Server(ThreadingHTTPServer):
        daemon_threads = True
        slots = threading.BoundedSemaphore(MAX_CLIENTS)

        def verify_request(self, request, client_address):
            return module.management_peer_allowed(policy, client_address[0])

        def process_request(self, request, client_address):
            if not self.slots.acquire(blocking=False):
                self.shutdown_request(request)
                return
            try:
                request.settimeout(5)
                super().process_request(request, client_address)
            except BaseException:
                self.slots.release()
                raise

        def process_request_thread(self, request, client_address):
            try:
                super().process_request_thread(request, client_address)
            finally:
                self.slots.release()

    return Server((policy["address"], http_port), Handler)


def main():
    try:
        module = load_policy()
        policy = module.read_policy()
        if policy is None:
            print("HTTP redirect inactive: local-only or no approved private LAN.", flush=True)
            return 0
        config = json.loads(CONFIG.read_text())
        port = config["bind_port"]
        if config["bind_host"] != "127.0.0.1" or type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError("Invalid HTTPS configuration")
        with make_server(module, policy, port) as server:
            print(f"HTTP redirect on {policy['address']}:80 to HTTPS {port}.", flush=True)
            server.timeout = 2
            while module.read_policy() == policy:
                server.handle_request()
        print("LAN policy changed; redirect closed.", flush=True)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"HTTP redirect unavailable ({type(exc).__name__}); HTTPS remains independent.", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
