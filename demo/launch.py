"""Serve the replay on loopback with outbound Python networking disabled."""
import ipaddress
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
APP = ROOT / "native" / "app.py"
os.chdir(APP.parent)


def loopback(endpoint):
    try:
        return ipaddress.ip_address(endpoint).is_loopback
    except ValueError:
        return endpoint == "localhost"


def local_only(event, args):
    if event == "socket.connect":
        address = args[1]
        if isinstance(address, tuple) and not loopback(address[0]):
            raise PermissionError("HalfBlue replay allows loopback connections only.")
    if event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr") and args[0] is not None and not loopback(args[0]):
        raise PermissionError("HalfBlue replay allows loopback DNS only.")


sys.addaudithook(local_only)

port = sys.argv[1] if len(sys.argv) == 2 else "8612"
if len(sys.argv) > 2 or len(port) > 5 or not port.isdecimal() or not 1024 <= int(port) <= 65535:
    raise SystemExit("Use a port from 1024 to 65535.")
from streamlit.web import cli  # noqa: E402

sys.argv = ["streamlit", "run", str(APP), "--server.address=127.0.0.1", f"--server.port={port}",
            "--server.headless=true", "--server.fileWatcherType=none", "--browser.gatherUsageStats=false"]
raise SystemExit(cli.main())
