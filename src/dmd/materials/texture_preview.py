"""Small Qt-backed texture decoder used by both browser and viewport previews."""
from __future__ import annotations

from PySide6.QtGui import QImage,QPixmap


def decode_texture_pixmap(data,path=""):
    if not data:return QPixmap()
    pixmap=QPixmap();suffix=str(path).rsplit(".",1)[-1].upper() if "." in str(path) else None
    if pixmap.loadFromData(data,suffix) or pixmap.loadFromData(data):return pixmap
    if str(path).lower().endswith(".tga"):
        image=_decode_tga(data)
        if image is not None:return QPixmap.fromImage(image)
    return QPixmap()


def _decode_tga(data):
    """Decode common Doom 3 uncompressed/RLE true-color and grayscale TGA files."""
    if len(data)<18:return None
    id_length=data[0];color_map=data[1];image_type=data[2];width=int.from_bytes(data[12:14],"little");height=int.from_bytes(data[14:16],"little");depth=data[16];descriptor=data[17]
    if color_map or image_type not in {2,3,10,11} or width<=0 or height<=0:return None
    channels=depth//8
    if channels not in ({1} if image_type in {3,11} else {3,4}):return None
    offset=18+id_length;count=width*height;pixels=[]
    def read_pixel(position):
        end=position+channels
        if end>len(data):raise ValueError
        raw=data[position:end]
        if channels==1:return (raw[0],raw[0],raw[0],255),end
        return (raw[2],raw[1],raw[0],raw[3] if channels==4 else 255),end
    try:
        if image_type in {2,3}:
            for _ in range(count):pixel,offset=read_pixel(offset);pixels.append(pixel)
        else:
            while len(pixels)<count:
                header=data[offset];offset+=1;run=(header&127)+1
                if header&128:pixel,offset=read_pixel(offset);pixels.extend([pixel]*run)
                else:
                    for _ in range(run):pixel,offset=read_pixel(offset);pixels.append(pixel)
    except (IndexError,ValueError):return None
    pixels=pixels[:count];rows=[pixels[row*width:(row+1)*width] for row in range(height)]
    if not descriptor&0x20:rows.reverse()
    if descriptor&0x10:rows=[list(reversed(row)) for row in rows]
    rgba=bytes(component for row in rows for pixel in row for component in pixel);return QImage(rgba,width,height,width*4,QImage.Format.Format_RGBA8888).copy()
