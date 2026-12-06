"""Draw an original clue-and-flag icon at native Windows icon sizes."""

from pathlib import Path

from PIL import Image, ImageDraw


def draw_icon(size):
    image = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(image)
    unit = size / 64

    def point(x, y):
        return round(x * unit), round(y * unit)

    def box(left, top, right, bottom, fill, radius):
        draw.rounded_rectangle((*point(left, top), *point(right, bottom)),
                               radius=max(1, round(radius * unit)), fill=fill)

    box(2, 2, 61, 61, "#142639", 12)
    for left, top, fill in ((9, 9, "#dce9eb"), (34, 9, "#276a70"),
                            (9, 34, "#276a70"), (34, 34, "#3c8385")):
        box(left, top, left + 21, top + 21, fill, 4)
    draw.line([point(16, 18), point(20, 14), point(20, 24)], fill="#174f56", width=max(1, round(3 * unit)))
    draw.line([point(16, 25), point(24, 25)], fill="#174f56", width=max(1, round(3 * unit)))
    draw.line([point(42, 40), point(42, 51)], fill="#fff3da", width=max(1, round(2 * unit)))
    draw.polygon([point(42, 40), point(51, 43), point(42, 47)], fill="#ffcd73")
    return image


if __name__ == "__main__":
    sizes = (16, 24, 32, 48, 64, 128, 256)
    path = Path(__file__).resolve().parents[2] / "minesweeper/desktop/app.ico"
    draw_icon(sizes[-1]).save(path, sizes=[(size, size) for size in sizes],
                              append_images=[draw_icon(size) for size in sizes[:-1]])
