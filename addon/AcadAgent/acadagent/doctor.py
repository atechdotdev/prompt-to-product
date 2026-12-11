"""doctor - `prompt2product --doctor`: print the setup check and exit (R1461).

    prompt2product --doctor            the text report
    prompt2product --doctor --json     the same as one JSON object
    prompt2product --doctor --engine codex

The AppImage's AppRun (branding/apprun_doctor_block.sh) and the macOS
bundle's Contents/Resources/bin/prompt2product-doctor run this file with
the bundled python and -I. It only reads: no window, no FreeCAD, no
network, no file writes.

Exit status: 0 every required check passes, 1 one is missing, 2 one could
not be checked, 64 a usage error.
"""
import os
import sys

if __name__ == "__main__" and not __package__:
    # Run as a script (python -I .../acadagent/doctor.py): -I does not put
    # the script's folder on sys.path, and the package's parent is needed
    # for `import acadagent`.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import json

USAGE_ERROR = 64
ENGINES = ("claude", "codex", "cursor")


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


def _parser():
    p = _Parser(prog="prompt2product --doctor",
                description="Check that this computer is ready to run "
                            "Prompt2Product.")
    p.add_argument("--json", action="store_true",
                   help="print the result as one JSON object")
    p.add_argument("--engine", choices=ENGINES,
                   help="the AI engine to check (default: the one chosen "
                        "in the app)")
    return p


def main(argv=None):
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        sys.stderr.write("%s\n%s: error: %s\n"
                         % (parser.format_usage().rstrip(), parser.prog, exc))
        return USAGE_ERROR
    except SystemExit as exc:          # --help
        return exc.code if isinstance(exc.code, int) else 0
    if __package__:
        from . import setup_check
    else:                              # run as a script
        from acadagent import setup_check
    checks = setup_check.run_checks(engine=args.engine)
    if args.json:
        sys.stdout.write(json.dumps(setup_check.report_json(checks),
                                    indent=2) + "\n")
    else:
        sys.stdout.write(setup_check.report_text(checks))
    sys.stdout.flush()
    return setup_check.exit_code(checks)


if __name__ == "__main__":
    sys.exit(main())
