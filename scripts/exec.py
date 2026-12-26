#!/usr/bin/env python3
"""Run one Python block in the live Selenium REPL on tmux target cowork:selenium.

usage: scripts/exec.py <<'PY'
...
PY

COWORK_TARGET and COWORK_TIMEOUT override the target and timeout.
"""

import os
import socket
import subprocess
import sys

PROG = os.path.basename(__file__)
# The block runs in the REPL's globals, so driver and snippets persist between runs. Output streams back as
# it prints, including tracebacks. A block is refused while the REPL is busy rather than typed into the
# running block.
TARGET = os.environ.get("COWORK_TARGET", "cowork:selenium")
TIMEOUT = float(os.environ.get("COWORK_TIMEOUT", "600"))

# Runs in a throwaway locals dict. Its socket carries stdout and stderr back to exec.py; closing it marks
# the end of the block. tb_next skips this wrapper so tracebacks start at the block.
WRAPPER = '''\
import socket, sys, traceback
s = socket.create_connection({addr!r})
o = s.makefile("w", encoding="utf-8", errors="backslashreplace")
o.reconfigure(line_buffering=True, write_through=True)
out, err = sys.stdout, sys.stderr
sys.stdout = sys.stderr = o
try:
    exec(compile({block!r}, "<block>", "exec"), globals())
except BaseException as e:
    tb = e.__traceback__.tb_next if e.__traceback__ else None
    traceback.print_exception(e, e, tb, file=o)
finally:
    sys.stdout, sys.stderr = out, err
    o.close()
    s.close()
'''


def fail(message):
    print(f"{PROG}: {message}", file=sys.stderr)
    return 1


def prompt(target):
    """The last non-empty pane line, or None when tmux cannot read the target."""
    r = subprocess.run(["tmux", "capture-pane", "-p", "-t", target], capture_output=True, text=True)
    if r.returncode:
        return None
    lines = [line.rstrip() for line in r.stdout.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] in ("-h", "--help"):
            print(__doc__.strip())
            return 0
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if sys.stdin.isatty():
        print(__doc__.strip(), file=sys.stderr)
        return 2
    block = sys.stdin.buffer.read()

    tail = prompt(TARGET)
    if tail is None:
        return fail(f"cannot read {TARGET}; is tmux running?")
    if tail != ">>>":
        return fail(f"{TARGET} is not at the '>>>' prompt; a block is still running, nothing was sent")

    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(TIMEOUT)
        wrapper = WRAPPER.format(addr=server.getsockname(), block=block)
        command = f"exec({wrapper!r}, globals(), {{}})"
        sent = subprocess.run(["tmux", "send-keys", "-t", TARGET, command, "Enter"], capture_output=True, text=True)
        if sent.returncode:
            reason = (sent.stderr or sent.stdout).strip() or f"tmux exited {sent.returncode}"
            if "can't find" in reason or "no server" in reason:
                return fail(f"{TARGET} is gone; ask the user to start it, then retry")
            return fail(f"tmux refused the block ({reason}); command was {len(command)} chars, split the block")

        try:
            conn, _ = server.accept()
            conn.settimeout(TIMEOUT)
            with conn, conn.makefile("rb") as lines:
                for line in lines:
                    sys.stdout.buffer.write(line)
                    sys.stdout.buffer.flush()
        except TimeoutError:
            return fail(f"no completion within {TIMEOUT:g}s; check the tmux pane")
    return 0


if __name__ == "__main__":
    sys.exit(main())
