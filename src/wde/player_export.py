"""Produce a self-contained offline player from the canonical packaged assets."""

import base64
from pathlib import Path
from .codec import atomic_write


def player_index():
    return Path(__file__).resolve().parent / "player" / "index.html"


def standalone_html():
    root = player_index().parent
    html = player_index().read_text(encoding="utf-8")
    assets = (
        ('<link rel="stylesheet" href="tokens.css" />', "tokens.css", "style"),
        ('<link rel="stylesheet" href="style.css" />', "style.css", "style"),
        ('<script src="decoder.js"></script>', "decoder.js", "script"),
        ('<script src="encoder.js"></script>', "encoder.js", "script"),
        ('<script src="app.js"></script>', "app.js", "script"),
    )
    for marker, filename, tag in assets:
        content = (root / filename).read_text(encoding="utf-8")
        if filename == "style.css":
            font_dir = root / "fonts"
            for name in ("Righteous-Regular.ttf", "Poppins-Regular.ttf", "Poppins-SemiBold.ttf"):
                font = font_dir / name
                asset = f'url("fonts/{font.name}")'
                if content.count(asset) != 1:
                    raise ValueError(f"unexpected font reference: {font.name}")
                encoded = base64.b64encode(font.read_bytes()).decode("ascii")
                content = content.replace(asset, f'url("data:font/ttf;base64,{encoded}")')
        if html.count(marker) != 1 or f"</{tag}" in content.lower():
            raise ValueError(f"unexpected player asset markup: {filename}")
        html = html.replace(marker, f"<{tag}>\n{content}\n</{tag}>")
    notices = "\n\n".join(
        (root / "fonts" / name).read_text(encoding="utf-8")
        for name in ("Righteous-OFL.txt", "Poppins-OFL.txt")
    )
    if "</script" in notices.lower():
        raise ValueError("unexpected font license markup")
    return html.replace("</head>", '<script type="text/plain" id="bundled-font-licenses">\n' + notices + "\n</script>\n</head>")



def export_player(path, *, overwrite=False):
    path = Path(path)
    if path.suffix.lower() != ".html":
        raise ValueError("standalone player output must have .html extension")
    content = standalone_html()
    atomic_write(path, lambda p: p.write_text(content, encoding="utf-8", newline="\n"), overwrite=overwrite)
    return path
