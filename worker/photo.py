import io
from datetime import datetime

from PIL import Image, UnidentifiedImageError
from PIL.ExifTags import GPS, IFD, Base
from pillow_heif import register_heif_opener

MODEL = 'pillow'

register_heif_opener()


def wants(entry, attachment):
    return attachment['kind'] == 'image'


def degrees(parts, ref):
    d, m, s = map(float, parts)
    return (d + m / 60 + s / 3600) * (-1 if ref in ('S', 'W') else 1)


def location(gps):
    if GPS.GPSLatitude not in gps or GPS.GPSLongitude not in gps:
        return None
    accuracy = gps.get(GPS.GPSHPositioningError)
    return {
        'lat': degrees(gps[GPS.GPSLatitude], gps.get(GPS.GPSLatitudeRef)),
        'lon': degrees(gps[GPS.GPSLongitude], gps.get(GPS.GPSLongitudeRef)),
        'accuracy': float(accuracy) if accuracy else None}


def taken(details):
    time = details.get(Base.DateTimeOriginal)
    offset = details.get(Base.OffsetTimeOriginal)
    if not time or not offset:
        return {}
    when = datetime.strptime(f'{time} {offset}', '%Y:%m:%d %H:%M:%S %z')
    return {'time': when.isoformat(),
            'offset': int(when.utcoffset().total_seconds() // 60)}


def read(data):
    try:
        exif = Image.open(io.BytesIO(data)).getexif()
    except UnidentifiedImageError:
        return {}
    return {'location': location(exif.get_ifd(IFD.GPSInfo)),
            **taken(exif.get_ifd(IFD.Exif))}
