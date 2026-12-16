import re
from datetime import timezone
from email import message_from_bytes, policy
from email.utils import getaddresses, parseaddr
from html.parser import HTMLParser
from imaplib import IMAP4_SSL
from pathlib import Path

import requests
import yaml

AUTHSERV = '.messagingengine.com'
REQUIRED = {'spf', 'dkim', 'dmarc'}
SIGNATURE = re.compile(r'^--[ \t]*$', re.M)
HIGHLIGHTED = ('Created with https://highlighted.app',
               'Highlights may be protected by copyright.')

config = yaml.safe_load(Path(__file__).with_name('config.yaml').read_text())
API = config.get('api') or 'http://localhost:8765/api'
SENDERS = {address.lower() for address in config['addresses']}
SKIP_TO = {address.lower() for address in config.get('to_address') or []}

api = requests.Session()
api.headers['Authorization'] = f"Bearer {config.get('token') or ''}"


class Text(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.parts = []
        self.feed(html)

    def handle_data(self, data):
        self.parts.append(data)


def authenticated(msg):
    results = {}
    for header in map(str, msg.get_all('Authentication-Results', [])):
        authserv, _, rest = header.partition(';')
        if not authserv.strip().endswith(AUTHSERV):
            break
        for method, result in re.findall(r'(?:^|;)\s*([\w-]+)=(\w+)', rest):
            results.setdefault(method, result)
    return all(results.get(method) == 'pass' for method in REQUIRED)


def skip_reason(msg):
    sender = parseaddr(str(msg['From']))[1].lower()
    to = getaddresses(map(str, msg.get_all('To', [])))
    recipients = {address.lower() for _, address in to}
    if sender not in SENDERS:
        return f'sender {sender} not allowed'
    if recipients & SKIP_TO:
        return f'sent to {" ".join(recipients & SKIP_TO)}'
    if not authenticated(msg):
        return f'{sender} failed SPF, DKIM, or DMARC'


def text(part):
    data = part.get_payload(decode=True).replace(b'\r\n', b'\n')
    return data.decode(part.get_content_charset('utf-8'))


def read(msg):
    parts = [p for p in msg.walk() if not p.is_multipart()]
    files = [p for p in parts if p.get_filename()]
    bodies = [p for p in parts if not p.get_filename()]
    plain = '\n\n'.join(text(p) for p in bodies
                        if p.get_content_type() == 'text/plain').strip()
    html = next((text(p) for p in bodies
                 if p.get_content_type() == 'text/html'), '')
    content = SIGNATURE.split(plain or ''.join(Text(html).parts))[0].strip()
    subject = str(msg['Subject'] or '')
    tags = subject.split()
    if 'reMarkable' in subject:
        tags, content = content.split('--')[0].split(), ''
    for part in files:
        if part.get_filename().lower().endswith('.txt'):
            lines = text(part).splitlines()
            content += '\n\n' + '\n'.join(
                line for line in lines if not line.startswith(HIGHLIGHTED))
            tags.append('_highlighted')
    attachments = [p for p in files
                   if not p.get_filename().lower().endswith('.txt')]
    return content.strip(), tags, attachments


def post(msg):
    content, tags, attachments = read(msg)
    when = msg['Date'].datetime
    if when.tzinfo is None:
        when = when.astimezone()
    r = api.post(f'{API}/entries', json={
        'content': content, 'tags': tags,
        'time': when.astimezone(timezone.utc).isoformat(timespec='seconds'),
        'offset': int(when.utcoffset().total_seconds() // 60),
        'source': 'email', 'source_id': msg['Message-ID']})
    r.raise_for_status()
    entry = r.json()
    if attachments and not entry['attachments']:
        api.post(f"{API}/entries/{entry['id']}/attachments", files=[
            ('files', (p.get_filename(), p.get_payload(decode=True),
                       p.get_content_type())) for p in attachments
        ]).raise_for_status()
    print(f"{when.isoformat()} {msg['Message-ID']} -> {entry['id']}")


def main():
    with IMAP4_SSL(config['imap']['host']) as imap:
        imap.login(config['imap']['username'], config['imap']['password'])
        imap.select('INBOX')
        for uid in imap.uid('search', None, 'UNSEEN')[1][0].split():
            raw = imap.uid('fetch', uid, '(BODY.PEEK[])')[1][0][1]
            msg = message_from_bytes(raw, policy=policy.default)
            if reason := skip_reason(msg):
                print('skipped:', reason)
                continue
            try:
                post(msg)
            except Exception as e:
                print(f"failed: {msg['Message-ID']}: {e!r}")
            else:
                imap.uid('store', uid, '+FLAGS', '\\Seen')


if __name__ == '__main__':
    main()
