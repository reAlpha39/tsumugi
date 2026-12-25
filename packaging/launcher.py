"""Tsumugi.exe's own script: release.sh puts it in the exe as __main__.py, and the bundled python\\ runs it."""
import sys
import traceback


def run(main) -> int:
    """The exit code; the reason a start failed goes to stderr."""
    try:
        main()
    except KeyboardInterrupt:
        return 0
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            return 1
        return e.code or 0
    except Exception:
        traceback.print_exc()
        return 1
    return 0


def start() -> None:
    from main import end_process, main  # backend/main.py, on sys.path through python313._pth
    main()
    end_process()


if __name__ == "__main__":
    code = run(start)
    if code and sys.stdin and sys.stdin.isatty():  # a double-clicked window would close before anyone can read it
        input("Tsumugi could not start. Press Enter to close this window.")
    sys.exit(code)
