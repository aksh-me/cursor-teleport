"""What the built app runs. PyInstaller needs a plain script, not a package's __main__."""
import sys

from cursor_teleport.__main__ import main

sys.exit(main(sys.argv[1:]))
