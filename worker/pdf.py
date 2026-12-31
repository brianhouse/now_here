import pymupdf

MODEL = 'pymupdf'


def wants(entry, attachment):
    return attachment['kind'] == 'pdf' and entry['source'] != 'remarkable'


def read(data):
    with pymupdf.open(stream=data) as pages:
        text = '\n\n'.join(page.get_text().strip() for page in pages)
    return {'kind': 'extracted', 'text': text.strip()}
