"""Entry point for the campaign runner: python -m aqua.attacks [options].

Runs the campaign from the package, so campaign.py loads once. Running
campaign.py directly with -m loads it twice, and the loop reports get dropped.
"""

import sys

from .campaign import main

raise SystemExit(main(sys.argv[1:]))
