import hashlib
import mimetypes
import os
import shutil
from pathlib import Path
from threading import Lock

import pypdfium2
from bson import ObjectId
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from db import config

ROOT = (Path(__file__).parent
        / config.get('files', '../data/files')).resolve()
ORIGINALS, THUMBNAILS = ROOT / 'originals', ROOT / 'thumbnails'
THUMBNAIL_SIZE = 600
UNKNOWN = 'application/octet-stream'

pdfium_lock = Lock()  # PDFium is not thread-safe
register_heif_opener()


def kind_of(content_type):
    if content_type == 'application/pdf':
        return 'pdf'
    main = content_type.split('/')[0]
    return main if main in ('image', 'audio', 'video') else 'file'


def original(attachment):
    return ORIGINALS / attachment['file']


def thumbnail(attachment):
    return THUMBNAILS / f"{attachment['id']}.webp"


def first_page(path):
    with pdfium_lock, pypdfium2.PdfDocument(path) as pdf:
        page = pdf[0]
        scale = THUMBNAIL_SIZE / max(page.get_size())
        return page.render(scale=scale).to_pil().copy()


def make_thumbnail(attachment):
    path = original(attachment)
    try:
        image = (first_page(path) if attachment['kind'] == 'pdf'
                 else ImageOps.exif_transpose(Image.open(path)))
        image.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE))
        image.save(thumbnail(attachment),
                   icc_profile=image.info.get('icc_profile'))
    except Exception as e:
        print(f"no thumbnail: {attachment['id']}: {e!r}")
        return False
    return True


def save(upload):
    filename = Path(upload.filename).name
    content_type = upload.content_type or UNKNOWN
    if content_type == UNKNOWN:
        content_type = mimetypes.guess_type(filename)[0] or UNKNOWN
    attachment_id = ObjectId()
    attachment = {
        'id': attachment_id, 'kind': kind_of(content_type),
        'filename': filename, 'content_type': content_type,
        'file': f'{attachment_id}{Path(filename).suffix.lower()}'}
    for folder in ORIGINALS, THUMBNAILS:
        folder.mkdir(parents=True, exist_ok=True)
    path = original(attachment)
    with path.open('xb') as f:
        shutil.copyfileobj(upload.file, f)
        f.flush()
        os.fsync(f.fileno())
    return attachment | {
        'size': path.stat().st_size,
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'thumbnail': attachment['kind'] in ('image', 'pdf')
        and make_thumbnail(attachment)}
