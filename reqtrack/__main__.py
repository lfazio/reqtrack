"""``python -m reqtrack`` : équivalent de la commande ``reqtrack``."""
import sys

from .cli import main

sys.exit(main())
