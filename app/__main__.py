"""Single-port startup for the Twiggy Genie web app, REST API, and authenticated /mcp server."""
import argparse
import importlib
import os
import socket
import sys


def check_port(host, port, label):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError as exc:
            raise RuntimeError(f"{label} port {port} is unavailable. Choose another port with --web-port.") from exc


def main():
    from . import config  # noqa: F401 - loads optional .env before reading env vars

    parser = argparse.ArgumentParser()
    parser.add_argument("--no-mcp", action="store_true", help="Disable internal Genie MCP URL")
    parser.add_argument("--web-port", type=int, default=int(os.getenv("PORT", os.getenv("TWIGGY_WEB_PORT", "8000"))))
    parser.add_argument("--mcp-port", type=int, default=0, help="Deprecated: MCP is now mounted at /mcp on the web port")
    args = parser.parse_args()
    if not (1 <= args.web_port <= 65535):
        parser.error("Port must be between 1 and 65535.")
    for module in ("fastapi", "uvicorn", "mcp", "google.genai", "httpx", "dotenv"):
        try:
            importlib.import_module(module)
        except ImportError:
            parser.exit(2, f"Missing dependency {module}. Install requirements.txt in the active environment.\n")
    host = os.getenv("TWIGGY_WEB_HOST", "127.0.0.1")
    from .catalogue import DATA
    if any(not (DATA / name).exists() for name in ("restaurants.json", "dishes.json")):
        if os.getenv("TWIGGY_AUTO_SEED") == "1":
            from scripts.seed import ensure_seeded
            ensure_seeded()
        else:
            parser.exit(2, "Catalogue files are missing. Run python -m scripts.seed <original-zip-path> first.\n")
    try:
        check_port(host, args.web_port, "Web")
        if args.no_mcp:
            os.environ.pop("TWIGGY_MCP_URL", None)
        else:
            connect_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
            os.environ.setdefault("TWIGGY_MCP_URL", f"http://{connect_host}:{args.web_port}/mcp")
        if not config.gemini_api_key() and not (config.llm_fallback_provider() == "groq" and config.groq_api_key()):
            print("GEMINI_API_KEY is unset. Explore, cart, favourites and orders work; Genie chat is unavailable.",
                  file=sys.stderr)
        import uvicorn
        uvicorn.run("app.main:app", host=host, port=args.web_port)
    except RuntimeError as exc:
        parser.exit(2, f"Startup failed: {exc}\n")


if __name__ == "__main__":
    main()
