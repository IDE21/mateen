"""Find the sheet of paper in a photo, and the rows of writing on it. With Pillow only: the program is packed without OpenCV."""

from array import array

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

DARK = 0.6  # of the light on the paper: ink is darker
SMALL = 300  # the sheet is looked for in a picture of this size
LEAST = 0.25  # of the photo that a sheet covers
STEP = 25  # how much lighter the sheet is than what it lies on
BESIDE = 0.5  # with more ink than this beside the sheet, for all the ink on it, the edge was a shadow and not the end of the paper


def _split(small: Image.Image) -> float:
    """The grey between the light and the dark part of a picture (Otsu)."""
    count = small.histogram()
    total, weight = sum(count), sum(i * n for i, n in enumerate(count))
    below = under = 0
    best, at = -1.0, 0
    for i, n in enumerate(count):
        below += n
        under += i * n
        if 0 < below < total:
            between = below * (total - below) * (under / below - (weight - under) / (total - below)) ** 2
            if between > best:
                best, at = between, i
    return at


def _largest(light: bytes, width: int, height: int) -> list[int]:
    """The largest connected part, as places in light."""
    left = bytearray(light)
    best: list[int] = []
    for start in range(len(left)):
        if left[start]:
            left[start] = 0
            part, at = [start], 0
            while at < len(part):
                here = part[at]
                at += 1
                x = here % width
                for near in (here - 1 if x else -1, here + 1 if x < width - 1 else -1, here - width, here + width):
                    if 0 <= near < width * height and left[near]:
                        left[near] = 0
                        part.append(near)
            if len(part) > len(best):
                best = part
    return best


def _corners(small: Image.Image, limit: float) -> tuple[float, list[tuple[int, int]]] | None:
    """The sheet that is lighter than limit: how large it is, and its corners from the top left, clockwise."""
    width, height = small.size
    part = _largest(small.point(lambda v: 255 if v > limit else 0).tobytes(), width, height)
    if not LEAST * width * height <= len(part) <= 0.97 * width * height:
        return None
    dots = [(p % width, p // width) for p in part]
    corners = [min(dots, key=lambda d: d[0] + d[1]), max(dots, key=lambda d: d[0] - d[1]),
               max(dots, key=lambda d: d[0] + d[1]), min(dots, key=lambda d: d[0] - d[1])]  # fmt: skip
    around = list(zip(corners, corners[1:] + corners[:1], strict=True))
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in around) / 2
    if area <= 0 or not 0.93 <= len(part) / area <= 1.07:  # another shape
        return None
    pixels, steps = small.load(), []
    for (ax, ay), (bx, by) in around:
        long = max(1.0, ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5)
        out = (by - ay) / long, (ax - bx) / long
        for k in range(1, 20):
            x, y = ax + (bx - ax) * k / 20, ay + (by - ay) * k / 20
            there = [(round(x + out[0] * s), round(y + out[1] * s)) for s in (-5, 6)]
            if all(0 <= u < width and 0 <= v < height for u, v in there):
                steps.append(pixels[there[0]] - pixels[there[1]])
    if len(steps) < 20 or sorted(steps)[len(steps) // 2] < STEP:
        return None
    return area, corners


def sheet(photo: Image.Image) -> Image.Image | None:
    """The sheet alone and straight, or None where no light sheet with four corners lies on something darker."""
    scale = SMALL / max(photo.size)
    if scale >= 1:
        return None
    small = photo.resize((max(1, round(photo.width * scale)), max(1, round(photo.height * scale))), Image.BOX)
    small = small.filter(ImageFilter.GaussianBlur(1)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))  # without the writing
    middle = _split(small)
    found = [f for share in (1, 0.8, 1.15) if (f := _corners(small, middle * share))]
    if not found:
        return None
    x_scale, y_scale = photo.width / small.width, photo.height / small.height
    corners = [((x + 0.5) * x_scale, (y + 0.5) * y_scale) for x, y in max(found)[1]]
    if _beside(photo, corners) > BESIDE:
        return None
    mid = sum(x for x, _ in corners) / 4, sum(y for _, y in corners) / 4
    a, b, c, d = [(mid[0] + (x - mid[0]) * 0.985, mid[1] + (y - mid[1]) * 0.985) for x, y in corners]  # not the edge itself
    far = lambda p, q: ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5  # noqa: E731
    width, height = int(max(far(a, b), far(d, c))), int(max(far(a, d), far(b, c)))
    if min(width, height) < 100:
        return None
    return photo.transform((width, height), Image.PERSPECTIVE, _straight(width, height, a, b, c, d), Image.BICUBIC)


def _beside(photo: Image.Image, corners: list[tuple[float, float]]) -> float:
    """The ink beside the sheet, for all the ink on it. The edge itself looks like ink and is not counted."""
    band = max(photo.size) // 25
    on, near = Image.new("L", photo.size), Image.new("L", photo.size)
    ImageDraw.Draw(on).polygon(corners, fill=255)
    ImageDraw.Draw(on).line([*corners, corners[0]], fill=0, width=band)
    ImageDraw.Draw(near).polygon(corners, fill=255)
    ImageDraw.Draw(near).line([*corners, corners[0]], fill=255, width=2 * band, joint="curve")
    ink = _ink(photo.filter(ImageFilter.MedianFilter(3)))
    inside, beside = (ImageStat.Stat(ImageChops.darker(ink, mask)).sum[0] for mask in (on, ImageChops.invert(near)))
    return beside / max(1, inside)


def _straight(width: int, height: int, a, b, c, d) -> list[float]:
    """The eight numbers that take the corners of a width x height picture to a, b, c and d (Heckbert, 1989)."""
    sx, sy = a[0] - b[0] + c[0] - d[0], a[1] - b[1] + c[1] - d[1]
    ux, uy, vx, vy = b[0] - c[0], b[1] - c[1], d[0] - c[0], d[1] - c[1]
    under = ux * vy - vx * uy
    g, h = (sx * vy - vx * sy) / under, (ux * sy - sx * uy) / under
    return [(b[0] - a[0] + g * b[0]) / width, (d[0] - a[0] + h * d[0]) / height, a[0],
            (b[1] - a[1] + g * b[1]) / width, (d[1] - a[1] + h * d[1]) / height, a[1], g / width, h / height]  # fmt: skip


def _ink(page: Image.Image) -> Image.Image:
    """White where there is writing, whatever the light on the page. The printed rules of the paper are left out."""
    small = page.resize((max(1, page.width // 8), max(1, page.height // 8)), Image.BOX)
    paper = small.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(3)).resize(page.size, Image.BILINEAR)
    ink = ImageChops.subtract(paper.point(lambda v: int(v * DARK)), page).point(lambda v: 255 if v else 0)
    rule = ink.resize((24, page.height), Image.BOX).point(lambda v: 255 if v > 200 else 0)
    rule = rule.resize(page.size, Image.NEAREST).filter(ImageFilter.MaxFilter(3))
    return ImageChops.subtract(ink, rule)


def rows(page: Image.Image) -> list[Image.Image]:
    """The page cut between its rows of writing, from the top."""
    share = array("f", _ink(page).convert("F").resize((1, page.height), Image.BOX).tobytes())
    count = [v * page.width / 255 for v in share]
    even = [sum(count[max(0, y - 2) : y + 3]) / 5 for y in range(len(count))]
    least = max(2, 0.06 * sorted(even)[int(0.95 * len(even))])
    found, start, last = [], None, 0
    for y, v in enumerate([*even, *[0] * 10]):
        if v > least:
            start, last = y if start is None else start, y
        elif start is not None and y - last > 8:
            if last - start > 14:
                found.append((start, last))
            start = None
    if not found:
        return []
    middle = sorted(b - a for a, b in found)[len(found) // 2]
    pad = middle // 4 + 6
    return [page.crop((0, max(0, a - pad), page.width, min(page.height, b + pad + 1))) for a, b in found if b - a > 0.35 * middle]
