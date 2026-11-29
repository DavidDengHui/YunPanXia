# -*- coding: utf-8 -*-
"""构建期图标生成：assets/app.svg → app.ico（多尺寸）+ app64.png（窗口图标内嵌用）。
用项目已有的 PySide6 渲染，不引入新运行时依赖。
运行：python make_icon.py
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SVG = os.path.join(HERE, "assets", "app.svg")
ICO = os.path.join(HERE, "assets", "app.ico")
PNG64 = os.path.join(HERE, "assets", "app64.png")
SIZES = (16, 24, 32, 48, 64, 128, 256)


def render_png(size):
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    renderer = QSvgRenderer(SVG)
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    renderer.render(p)
    p.end()
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def main():
    pngs = {s: render_png(s) for s in SIZES}
    with open(PNG64, "wb") as f:
        f.write(pngs[64])
    # 手写 ICO 容器（PNG 压缩条目，Vista+ 支持）
    with open(ICO, "wb") as f:
        f.write(struct.pack("<HHH", 0, 1, len(SIZES)))
        offset = 6 + 16 * len(SIZES)
        for s in SIZES:
            data = pngs[s]
            f.write(struct.pack("<BBBBHHII",
                                s % 256, s % 256, 0, 0, 1, 32,
                                len(data), offset))
            offset += len(data)
        for s in SIZES:
            f.write(pngs[s])
    print("ICO:", ICO, os.path.getsize(ICO), "bytes")
    print("PNG64:", PNG64, os.path.getsize(PNG64), "bytes")


if __name__ == "__main__":
    main()