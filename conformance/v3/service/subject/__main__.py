"""Run the subject as its OWN OS PROCESS.

Blindness is structural, not a matter of discipline: the witness cannot reach inside
a separate process, and a real socket means content negotiation and response headers
exist — which is what makes `Vary` and multi-chunk framing reachable here at all.

Prints the chosen port on stdout as `LISTENING <port>` so a parent can wait for it.
"""
import json
import sys

from . import capabilities as caps
from .app import serve


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    profile = caps.profile_from_name(sys.argv[2] if len(sys.argv) > 2 else None)
    # argv[3]: advertised pull transports as JSON, e.g. '{"jsonl": false}'. A runtime
    # parameter so a run can advertise a transport FALSE and the decline path becomes
    # reachable against this subject -- it was previously exercisable only against a
    # foreign host, which is how the missing advertisement/behaviour coupling in
    # `_pull` survived here unnoticed.
    pull_transports = (json.loads(sys.argv[3]) if len(sys.argv) > 3 else None) or None
    # argv[4]: per-primitive advertisement overrides as JSON, e.g.
    # '{"export": {"selector": false}}'. The general form of argv[3]: the handlers read
    # the advertised document, so an override here changes behaviour too.
    advertise = (json.loads(sys.argv[4]) if len(sys.argv) > 4 else None) or None
    httpd = serve(port=port, profile=profile, pull_transports=pull_transports,
                  advertise=advertise)
    print("LISTENING %d" % httpd.server_address[1], flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
