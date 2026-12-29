"""Live pictures from the browser (pages under /ext/live/): mirror a screen, tab or camera, a drawing
board and a music visualizer. The pages render at matrix size, Dotstage only shows the picture
(see dotstage/browser_screen.py).
"""

from __future__ import annotations

from dotstage.browser_screen import BrowserScreen, add_stream


def setup(api) -> None:
    @api.register_node("live_screen")
    class LiveScreen(BrowserScreen):
        """The picture from a Live page (also usable in your own scenes)."""

    add_stream(api, LiveScreen, "Live")
