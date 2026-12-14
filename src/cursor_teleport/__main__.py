"""Entry point. The guardian must not load Qt, so switches are handled first."""
import sys


def main(args: list[str]) -> int:
    if args[:1] == ["--guardian"]:
        from . import cursor_hide, guardian

        guardian.run(int(args[1]), guardian.SharedState(), cursor_hide.show)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
