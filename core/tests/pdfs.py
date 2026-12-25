"""Small PDFs written by hand, so that the tests need no other program."""

import zlib

A4 = (595, 842)
WIDE = 6  # width of every letter at size 12
CMAP = b"""/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /X def /CMapType 2 def
1 begincodespacerange <0000> <FFFF> endcodespacerange 1 beginbfrange <0000> <FFFF> <0000> endbfrange
endcmap CMapName currentdict /CMap defineresource pop end end"""


def text(x: float, y: float, words: str, before: str = "", size: int = 12) -> bytes:
    """Letters from left to right as they stand on the page. y: from the top."""
    return f"q BT {before} /F1 {size} Tf 1 0 0 1 {x} {A4[1] - y} Tm <{words.encode('utf-16-be').hex()}> Tj ET Q\n".encode()


def right(y: float, words: str, edge: float = 523) -> bytes:
    return text(edge - WIDE * len(words), y, words)


def grid(xs: list[float], ys: list[float]) -> bytes:
    out = [f"{x} {A4[1] - ys[0]} m {x} {A4[1] - ys[-1]} l S\n" for x in xs]
    return "".join(out + [f"{xs[0]} {A4[1] - y} m {xs[-1]} {A4[1] - y} l S\n" for y in ys]).encode()


def write(path, *pages: bytes, extra: bytes = b"", size: tuple[int, int] = A4):
    """One page for each content. extra: added to the trailer."""
    kids = b" ".join(b"%d 0 R" % (6 + 2 * n) for n in range(len(pages)))
    body = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[%s]/Count %d>>" % (kids, len(pages)),
            b"<</Type/Font/Subtype/Type0/BaseFont/Any/Encoding/Identity-H/ToUnicode 5 0 R/DescendantFonts[4 0 R]>>",
            b"<</Type/Font/Subtype/CIDFontType2/BaseFont/Any/DW %d/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>"
            b"/FontDescriptor<</Type/FontDescriptor/FontName/Any/Ascent 800/Descent -200/Flags 4>>>>" % (WIDE * 1000 // 12),
            b"<</Length %d>>stream\n%s\nendstream" % (len(CMAP), CMAP)]  # fmt: skip
    for n, content in enumerate(pages):
        packed = zlib.compress(content)
        body += [b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 %d %d]/Contents %d 0 R/Resources<</Font<</F1 3 0 R>>>>>>" % (*size, 7 + 2 * n),
                 b"<</Length %d/Filter/FlateDecode>>stream\n%s\nendstream" % (len(packed), packed)]  # fmt: skip
    out, at = b"%PDF-1.4\n", []
    for n, b in enumerate(body, 1):
        at.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, b)
    table = b"".join(b"%010d 00000 n \n" % a for a in at)
    out += b"xref\n0 %d\n0000000000 65535 f \n%strailer<</Size %d/Root 1 0 R%s>>\nstartxref\n%d\n%%%%EOF" % (len(body) + 1, table, len(body) + 1, extra, len(out))
    path.write_bytes(out)
    return path
