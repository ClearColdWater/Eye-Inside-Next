"""The mod opens the loopback listener and launches this process with --port."""

import argparse
import json
import logging
import socket

from eye_inside.session import RequestError, Session

PROTOCOL = 2
LOGGER = logging.getLogger("eye_inside.bridge")


def dispatch(session, raw):
    request = json.loads(raw)
    if not isinstance(request, dict) or not isinstance(request.get("cmd"), str):
        raise ValueError("Expected a command object")
    cmd = request["cmd"]
    params = request.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("Expected an object for params")
    if cmd == "hello":
        if params.get("protocol") != PROTOCOL:
            raise RequestError("unsupported_protocol", f"Expected protocol {PROTOCOL}")
        return {"protocol": PROTOCOL, "backendVersion": session.catalog.version}
    if cmd == "ping":
        return {"pong": True}
    if cmd == "shutdown":
        return {"closing": True}
    return session.command(cmd, params)


def serve(port):
    session = Session()
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
            sock.settimeout(None)
            with sock.makefile("rb") as reader:
                for line in reader:
                    closing = False
                    try:
                        result = dispatch(session, line)
                        closing = result.get("closing", False)
                        reply = {"ok": True, "result": result}
                    except RequestError as exc:
                        closing = exc.code == "unsupported_protocol"
                        reply = {"ok": False, "error": {"code": exc.code, "message": str(exc)}}
                    except (ValueError, TypeError, OverflowError) as exc:
                        reply = {"ok": False, "error": {"code": "bad_request", "message": str(exc)}}
                    except Exception:
                        LOGGER.exception("Request failed")
                        reply = {"ok": False, "error": {"code": "internal", "message": "Internal error"}}
                    sock.sendall((json.dumps(reply, allow_nan=False, separators=(",", ":")) + "\n").encode())
                    if closing:
                        break
    finally:
        session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    serve(parser.parse_args().port)
