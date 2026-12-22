"""Export the shared vector mark to Windows and Android. Run from the repo root."""
from pathlib import Path
import struct
from PySide6.QtCore import QRectF, QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

res = Path('android/app/src/main/res')
drawable = res / 'drawable-nodpi'
drawable.mkdir(parents=True, exist_ok=True)
svg = Path('shared/rav.svg').read_text()

def render(size, padding=0):
    source = svg
    if padding:
        source = source.replace('rx="25"', 'rx="0"')
        source = source[:source.index('<rect')] + source[source.index('<path'):]
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(source.encode())).render(painter, QRectF(padding, padding, size-2*padding, size-2*padding))
    painter.end()
    return image

assert render(432, 36).save(str(drawable / 'foreground.png'))
assert render(288).save(str(drawable / 'mark.png'))
sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
header = struct.pack('<HHH', 0, 1, len(sizes))
images = b''
for size in sizes:
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    assert render(size).save(buf, 'PNG')
    data = bytes(buf.data())
    header += struct.pack('<BBBBHHII', size%256, size%256, 0, 0, 1, 32, len(data),
                          6 + 16*len(sizes) + len(images))
    images += data
Path('rav.ico').write_bytes(header + images)