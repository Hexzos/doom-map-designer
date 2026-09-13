import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication
from dmd.materials.texture_preview import decode_texture_pixmap


def test_uncompressed_tga_decodes_without_qt_image_plugin():
    QApplication.instance() or QApplication([])
    header=bytes((0,0,2,0,0,0,0,0,0,0,0,0,2,0,1,0,24,0x20));data=header+bytes((0,0,255,0,255,0));pixmap=decode_texture_pixmap(data,"textures/test.tga");image=pixmap.toImage()
    assert not pixmap.isNull() and QColor(image.pixel(0,0)).red()>200 and QColor(image.pixel(1,0)).green()>200
