"""Builds the Android adaptive launcher icon from assets/branding/icon.png.

The original draws the cap and book on a rounded navy tile. Launchers that mask icons themselves (stock Android, AOSP ROMs)
put a plain PNG on a white backing, so the tile showed as a square inside a square. This lifts the artwork off the tile
into a transparent foreground layer and leaves the tile's gradient to res/drawable/ic_launcher_background.xml.

    python scripts/make_adaptive_icon.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "android/app/src/main/res"
DENSITIES = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
ART_WIDTH_DP = 58  # of the 108dp layer; keeps the book's corners inside a circle mask

src = np.asarray(Image.open(ROOT / "assets/branding/icon.png").convert("RGB"), dtype=float)
h, w, _ = src.shape

# The tile's own background is a smooth gradient: fit one to the tile's interior away from anything bright or dark that
# stands out from its row, so the artwork can be measured against it.
inner = src[130:h - 130, 130:w - 130]
yy, xx = np.mgrid[0:inner.shape[0], 0:inner.shape[1]] / inner.shape[0]
art = np.abs(inner - np.median(inner, axis=1, keepdims=True)).max(axis=2) > 14
art = np.asarray(Image.fromarray(art.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(41))) > 0
terms = np.stack([xx ** i * yy ** j for i in range(4) for j in range(4 - i)], axis=-1)
fit, *_ = np.linalg.lstsq(terms[~art], inner[~art], rcond=None)
bg = np.clip(terms @ fit, 0, 255)

# Colour-to-alpha against that background: the least opacity that reproduces each pixel lighter than it. The dark
# outlines are near the background colour anyway, so they drop out; a small knee clears the remaining speckle.
lift = np.clip((inner - bg) / np.maximum(255 - bg, 1), 0, 1).max(axis=2)
alpha = np.clip((lift - 0.08) / 0.92, 0, 1)
# The fit drifts towards the tile's lit rim, so keep only what lies near the artwork itself: the patch joined to the
# brightest pixel (the cap), which leaves out stray specks of rim light.
near = Image.fromarray((lift > 0.3).astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(61))
seed = np.unravel_index(lift.argmax(), lift.shape)
ImageDraw.floodfill(near, (int(seed[1]), int(seed[0])), 128)
near = Image.fromarray((np.asarray(near) == 128).astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(15))
alpha *= np.asarray(near, dtype=float) / 255
colour = bg + (inner - bg) / np.maximum(lift, 1e-3)[..., None]
layer = np.dstack([np.clip(colour, 0, 255), alpha * 255]).astype(np.uint8)

# Crop to the artwork (its glow included) and centre it on the 108dp layer.
ys, xs = np.nonzero(alpha > 0.02)
artwork = Image.fromarray(layer).crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
for name, scale in DENSITIES.items():
    size = round(108 * scale)
    width = round(ART_WIDTH_DP * scale)
    piece = artwork.resize((width, round(artwork.height * width / artwork.width)), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size))
    canvas.paste(piece, ((size - piece.width) // 2, (size - piece.height) // 2))
    canvas.save(RES / f"mipmap-{name}/ic_launcher_foreground.png", optimize=True)

def hex_colour(y: int) -> str:
    return "#%02X%02X%02X" % tuple(int(v) for v in src[y - 10:y + 10, 190:210].mean(axis=(0, 1)))

# For ic_launcher_background.xml, sampled down the tile's left side clear of the artwork.
print("background top/centre/bottom:", hex_colour(150), hex_colour(h // 2), hex_colour(h - 150), "crop", artwork.size)
