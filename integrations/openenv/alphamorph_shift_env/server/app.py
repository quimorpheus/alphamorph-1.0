"""FastAPI application for the AlphaMorph SHIFT environment (OpenEnv ``create_app``).

Endpoints (OpenEnv 1.0.0): WS /ws (stateful sessions: reset / step / state), POST /reset, POST /step, GET /state,
GET /schema, GET /metadata, GET /health. Episodes are stateful only over the WebSocket session used by the client;
the HTTP /reset and /step endpoints act on a fresh, throw-away instance per request (OpenEnv behaviour).

Run:
    uv run --project . server                      # or: python -m alphamorph_shift_env.server.app --port 8000
    uvicorn alphamorph_shift_env.server.app:app --host 127.0.0.1 --port 8000
Environment variable SHIFT_MAX_SESSIONS (default 8) bounds concurrent WebSocket sessions.
"""
import os

try:
    from openenv.core.env_server.http_server import create_app
except Exception as e:  # pragma: no cover
    raise ImportError("openenv is required: install this package with its dependencies (uv sync)") from e

try:
    from ..models import ENV_NAME, ShiftAction, ShiftObservation, ShiftResetRequest, ShiftState
    from .shift_environment import ShiftEnvironment
except ImportError:   # pragma: no cover - started from inside the package folder (Docker image)
    from alphamorph_shift_env.models import ENV_NAME, ShiftAction, ShiftObservation, ShiftResetRequest, ShiftState
    from alphamorph_shift_env.server.shift_environment import ShiftEnvironment


def _max_sessions():
    v = os.getenv("SHIFT_MAX_SESSIONS", "8")
    n = int(v) if v.isdigit() else 8
    return max(1, min(n, 256))


app = create_app(
    ShiftEnvironment,
    ShiftAction,
    ShiftObservation,
    env_name=ENV_NAME,
    max_concurrent_envs=_max_sessions(),
    state_cls=ShiftState,
    reset_cls=ShiftResetRequest,
)


def main():
    """Entry point: ``uv run --project . server`` or ``python -m alphamorph_shift_env.server.app``."""
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="AlphaMorph SHIFT OpenEnv server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
