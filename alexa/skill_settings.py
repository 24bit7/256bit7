"""
photo box - your settings, kept apart from the skill's code.

In the Alexa console's Code tab, create a file called skill_settings.py next to
lambda_function.py, paste this in and fill in the two values. Keep this file
out of screen recordings and never commit your real values to GitHub: the copy
in the 256bit7 repo holds placeholders only.
"""

# Your Tailscale Funnel address with /256bit7 on the end, e.g. https://desktop-abc123.tailxxxx.ts.net/256bit7
PHOTO_URL = "https://YOUR-PC.YOUR-TAILNET.ts.net/256bit7"

# The key from 256bit7's Voice card (the Copy button).
PHOTO_KEY = "PASTE-YOUR-KEY-HERE"
