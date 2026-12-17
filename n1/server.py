"""Local static server for N1 — Track your rebuild (I am Daniel / Aergia Studio).

Runs strictly on localhost (127.0.0.1) with zero external dependencies.
Usage:
    python server.py
    N1_PORT=5173 python server.py
"""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial
import os


def main() -> None:
    port = int(os.environ.get("N1_PORT", "5173"))
    root = os.path.dirname(os.path.abspath(__file__))
    handler = partial(SimpleHTTPRequestHandler, directory=root)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"N1 Health Self-Experiment Tracker running at http://localhost:{port}/")
    print("Data stays 100% local in your browser. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down N1 server.")
        server.server_close()


if __name__ == "__main__":
    main()
