"""Малює іконку програми: червоний squircle, play-трикутник донизу (= стрілка) і лоток."""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = Path(__file__).parent
S = 2048  # малюємо з запасом, потім зменшуємо (антиаліасинг)
k = S / 1024


def px(v):
    return int(v * k)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# --- фон: діагональний градієнт у формі squircle ---
c1, c2 = (255, 92, 92), (176, 14, 40)
grad = Image.new("RGB", (S, S))
gd = ImageDraw.Draw(grad)
for i in range(0, 2 * S, 4):
    gd.line([(i, 0), (0, i)], fill=lerp(c1, c2, i / (2 * S)), width=6)

bg_mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(bg_mask).rounded_rectangle([px(56), px(56), px(968), px(968)], radius=px(220), fill=255)

icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
icon.paste(grad, (0, 0), bg_mask)

# легкий глянець зверху
gloss = Image.new("L", (S, S), 0)
ImageDraw.Draw(gloss).ellipse([px(-200), px(-620), px(1224), px(470)], fill=30)
gloss = gloss.filter(ImageFilter.GaussianBlur(px(10)))
gloss = ImageChops.multiply(gloss, bg_mask)
icon = Image.composite(Image.new("RGBA", (S, S), (255, 255, 255, 255)), icon, gloss)
icon.putalpha(bg_mask)

# --- гліф: закруглений трикутник донизу + лоток ---
glyph = Image.new("L", (S, S), 0)
g = ImageDraw.Draw(glyph)
r = px(46)  # радіус закруглення кутів трикутника
tri = [(px(292) + r, px(262) + r * 0.6), (px(732) - r, px(262) + r * 0.6), (px(512), px(640) - r * 1.4)]
g.polygon(tri, fill=255)
for a, b in zip(tri, tri[1:] + tri[:1]):
    g.line([a, b], fill=255, width=2 * r)
for x, y in tri:
    g.ellipse([x - r, y - r, x + r, y + r], fill=255)
g.rounded_rectangle([px(282), px(716), px(742), px(796)], radius=px(40), fill=255)

# тінь під гліфом
shadow = glyph.filter(ImageFilter.GaussianBlur(px(18)))
shadow = ImageChops.offset(shadow, 0, px(18)).point(lambda v: int(v * 0.35))
shadow = ImageChops.multiply(shadow, bg_mask)
icon.paste((60, 0, 10, 255), (0, 0), shadow)
icon.putalpha(bg_mask)
icon.paste((255, 255, 255, 255), (0, 0), glyph)

final = icon.resize((1024, 1024), Image.LANCZOS)
final.save(HERE / "icon.png")
final.save(HERE / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("ok")
