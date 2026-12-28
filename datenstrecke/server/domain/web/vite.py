"""Where the page finds the files of the Studio: at Vite in development, and among the built ones in a release.

The proxy serves Vite on the origin of the page, because a browser starts no worker from another one.
"""

import json
from pathlib import Path

BASE = "/static/studio/"
ENTRY = "src/app/main.tsx"

LIVE = f"""\
<script type="module">
      import RefreshRuntime from "{BASE}@react-refresh";
      RefreshRuntime.injectIntoGlobalHook(window);
      window.$RefreshReg$ = () => {{}};
      window.$RefreshSig$ = () => (type) => type;
      window.__vite_plugin_react_preamble_installed__ = true;
    </script>
    <script type="module" src="{BASE}@vite/client"></script>
    <script type="module" src="{BASE}{ENTRY}"></script>"""


def built_tags(manifest: Path) -> str:
    """The tags for the entry of the Studio, and for everything that it loads at once."""
    chunks = json.loads(manifest.read_text())
    waiting, seen = [ENTRY], list[str]()
    while waiting:
        name = waiting.pop(0)
        if name not in seen:
            seen.append(name)
            waiting += chunks[name].get("imports", [])
    styles = dict.fromkeys(style for name in seen for style in chunks[name].get("css", []))
    return "\n    ".join(
        [
            *(f'<link rel="stylesheet" href="{BASE}{style}" />' for style in styles),
            f'<script type="module" crossorigin src="{BASE}{chunks[ENTRY]["file"]}"></script>',
            *(f'<link rel="modulepreload" crossorigin href="{BASE}{chunks[name]["file"]}" />' for name in seen[1:]),
        ]
    )


def page_make(folder: Path, *, live: bool) -> bytes:
    """The one page of the Studio. It holds nothing about whoever asks, so every process makes it once."""
    template = Path(__file__).with_name("studio.html").read_text()
    return template.replace("{tags}", LIVE if live else built_tags(folder / "manifest.json")).encode()
