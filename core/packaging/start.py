"""Entry point of the packed program. It has no console, so there is nowhere to print."""

import os
import sys

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

from mateen.app import main  # noqa: E402

main()
