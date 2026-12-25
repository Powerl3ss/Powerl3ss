"""Change le portrait : python image_to_ascii.py image.png
Nécessite Pillow (pip install pillow). Fond uni ou transparent conseillé (il est retiré).
Puis relance : python generate.py
"""
import sys
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageOps

COLS, ROWS = 62, 40
RAMP = ".:;!|?i}k$#@"
TOLERANCE = 28            # augmente si le fond reste visible, baisse si le sujet est rogné

img = ImageOps.exif_transpose(Image.open(sys.argv[1])).convert("RGBA")
img = ImageOps.contain(img, (COLS * 10, ROWS * 20))
alpha = img.getchannel("A")
rgb = img.convert("RGB")
if alpha.getextrema()[0] == 255:       # pas de transparence : on retire le fond depuis les coins
    marker = (255, 0, 255)
    filled = rgb.copy()
    for corner in ((0, 0), (img.width - 1, 0)):
        ImageDraw.floodfill(filled, corner, marker, thresh=TOLERANCE)
    diff = ImageChops.difference(filled, Image.new("RGB", img.size, marker)).convert("L")
    alpha = diff.point(lambda p: 255 if p else 0)
gray = ImageOps.autocontrast(rgb.convert("L"), cutoff=1, mask=alpha)
size = (max(1, img.width // 10), max(1, img.height // 20))
gray, alpha = (i.resize(size, Image.Resampling.BOX) for i in (gray, alpha))

art = Path(__file__).with_name("art")
art.mkdir(exist_ok=True)
for theme in ("dark", "light"):
    chars, tones = [], []
    for y in range(size[1]):
        c = t = ""
        for x in range(size[0]):
            v = gray.getpixel((x, y)) / 255
            v = v if theme == "dark" else 1 - v
            seen = alpha.getpixel((x, y)) > 100
            c += RAMP[min(len(RAMP) - 1, int(v * len(RAMP)))] if seen else " "
            t += str(min(7, int(v * 8))) if seen else " "
        chars.append(c)
        tones.append(t)
    (art / f"{theme}.txt").write_text("\n".join(chars) + "\n", encoding="utf-8")
    (art / f"{theme}.tones.txt").write_text("\n".join(tones) + "\n", encoding="utf-8")
print("Portrait mis à jour, lance maintenant : python generate.py")
