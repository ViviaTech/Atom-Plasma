"""python -m atomvoice run: the voice agent (started by bin/atom-voice inside its venv)."""
import logging
import os
import signal
import sys


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    for noisy in ("httpx2", "httpcore2", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if sys.argv[1:2] != ["run"]:
        raise SystemExit("usage: python -m atomvoice run (normally started by bin/atom-voice)")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    from .agent import Agent
    ag = None
    try:
        ag = Agent()
        ag.run()
    except SystemExit:
        if ag is not None:
            try:
                ag.mic.stop()
                ag.brain.reset()
            except Exception:
                pass
        raise
    except Exception:
        # leave at once: a normal interpreter exit while the audio and ONNX threads still run native code can
        # corrupt the heap and dump core; systemd restarts the agent
        logging.getLogger("atomvoice").exception("the agent stopped")
        logging.shutdown()
        os._exit(1)


if __name__ == "__main__":
    main()
