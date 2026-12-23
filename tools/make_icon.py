"""Draws the icon: three connections run into a shield, two come out, one is stopped.

    uv run --no-project --with pillow python tools/make_icon.py     # writes assets/icon.png
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE, SS = 256, 8  # drawn at 8x and made smaller
N = SIZE * SS
TOP, BOTTOM = (24, 28, 58), (12, 58, 72)
WARM, COOL = (255, 122, 89), (92, 225, 230)


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def bezier(p0, p1, p2, p3, steps=80):
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        yield tuple(N * (u**3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t**3 * d) for a, b, c, d in zip(p0, p1, p2, p3))


def shield() -> list[tuple[float, float]]:
    right = [*bezier((0.5, 0.17), (0.57, 0.23), (0.66, 0.26), (0.745, 0.265)),
             *bezier((0.745, 0.265), (0.765, 0.55), (0.69, 0.74), (0.5, 0.84))]
    return right + [(N - x, y) for x, y in reversed(right)]


def main() -> None:
    img = Image.new("RGBA", (N, N))
    back = Image.new("RGBA", (N, N))
    lines = ImageDraw.Draw(back)
    for y in range(N):
        lines.line([(0, y), (N, y)], fill=lerp(TOP, BOTTOM, y / (N - 1)))
    mask = Image.new("L", (N, N), 0)
    ImageDraw.Draw(mask).rounded_rectangle([N * 0.03, N * 0.03, N * 0.97, N * 0.97], N * 0.22, fill=255)
    img.paste(back, (0, 0), mask)
    d = ImageDraw.Draw(img)

    def dot(x, y, r, color):
        d.ellipse([x - r, y - r, x + r, y + r], fill=color)

    outline = shield()
    d.polygon(outline, fill=(24, 62, 88))
    for i, (x, y) in enumerate(outline):  # discs along the edge: round joins
        nx, ny = outline[(i + 1) % len(outline)]
        for k in range(8):
            dot(x + (nx - x) * k / 8, y + (ny - y) * k / 8, N * 0.016, COOL)

    for y, end, color in ((0.38, 0.87, COOL), (0.5, 0.5, WARM), (0.62, 0.87, COOL)):
        y *= N
        d.line([(N * 0.13, y), (N * end, y)], fill=color, width=round(N * 0.032))
        dot(N * 0.13, y, N * 0.034, color)
        dot(N * end, y, N * (0.034 if color == COOL else 0.052), color)

    out = Path(__file__).resolve().parents[1] / "assets" / "icon.png"
    out.parent.mkdir(exist_ok=True)
    img.resize((SIZE, SIZE), Image.LANCZOS).save(out)


if __name__ == "__main__":
    main()
