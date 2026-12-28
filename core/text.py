import re

from diff_match_patch import diff_match_patch

LINK = re.compile(r'\bnh/([0-9a-f]{24})\b')
OCR_MARKER = re.compile(r'^</?ocr>$')
LINE_MARKUP = re.compile(r'^(#+|[-*+]\s+\[[ xX]\]|[-*+>]|\d+[.)])\s*')

dmp = diff_match_patch()


def links(content):
    return list(dict.fromkeys(LINK.findall(content)))


def preview(content):
    lines = (line.strip() for line in content.splitlines())
    first = next((s for s in lines if s and not OCR_MARKER.match(s)), '')
    return LINE_MARKUP.sub('', first)[:90]


def add_block(content, text, ocr):
    block = f'<ocr>\n\n{text}\n\n</ocr>' if ocr else text
    return '\n\n'.join(filter(None, (content, block)))


def reverse_patch(old, new):
    return dmp.patch_toText(dmp.patch_make(new, old))


def rewind(content, patch):
    return dmp.patch_apply(dmp.patch_fromText(patch), content)[0]


def merge(base, mine, theirs):
    if not base:
        return '\n\n'.join(filter(None, (mine, theirs)))
    merged, applied = dmp.patch_apply(dmp.patch_make(base, mine), theirs)
    return merged if all(applied) else None
