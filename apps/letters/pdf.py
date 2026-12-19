"""A minimal single-page PDF writer (PDF 1.4, standard Helvetica fonts) using only the standard
library. It supports what a decision letter needs: text, filled rectangles and lines.

Coordinates are in points from the top-left of an A4 page, which is easier to lay out than PDF's
bottom-left origin."""
import zlib

A4 = (595.28, 841.89)
FONTS = {"regular": "F1", "bold": "F2"}

# Average Helvetica glyph widths (per 1000 em) for word wrapping; exact metrics aren't needed.
_NARROW, _WIDE = set("iljtfI.,;:!'|() "), set("mwMW@%")


def _width(text, size):
    return sum(278 if c in _NARROW else 833 if c in _WIDE else 556 for c in text) * size / 1000


def _escape(text):
    text = text.encode("cp1252", "replace").decode("cp1252")
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def wrap(text, size, max_width):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            candidate = f"{line} {word}".strip()
            if line and _width(candidate, size) > max_width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines


class Page:
    def __init__(self):
        self.ops = []
        self.h = A4[1]

    def text(self, x, y, text, size=10.5, font="regular", color=(0.12, 0.15, 0.2)):
        r, g, b = color
        self.ops.append(f"BT /{FONTS[font]} {size} Tf {r} {g} {b} rg {x:.2f} {self.h - y:.2f} Td ({_escape(text)}) Tj ET")

    def paragraph(self, x, y, text, width, size=10.5, leading=1.45, **kw):
        for line in wrap(text, size, width):
            self.text(x, y, line, size, **kw)
            y += size * leading
        return y

    def rect(self, x, y, w, h, color):
        r, g, b = color
        self.ops.append(f"{r} {g} {b} rg {x:.2f} {self.h - y - h:.2f} {w:.2f} {h:.2f} re f")

    def line(self, x1, y1, x2, y2, color=(0.85, 0.87, 0.9), width=0.8):
        r, g, b = color
        self.ops.append(f"{r} {g} {b} RG {width} w {x1:.2f} {self.h - y1:.2f} m {x2:.2f} {self.h - y2:.2f} l S")

    def render(self, title="Document"):
        content = zlib.compress("\n".join(self.ops).encode("cp1252", "replace"))
        objects = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {A4[0]} {A4[1]}] "
             "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>").encode(),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
            b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(content) + content + b"\nendstream",
            f"<< /Title ({_escape(title)}) /Producer (CreditWise) >>".encode("cp1252", "replace"),
        ]
        out, offsets = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
        for i, obj in enumerate(objects, 1):
            offsets.append(len(out))
            out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
        out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
        out += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, len(objects), xref)
        return bytes(out)
