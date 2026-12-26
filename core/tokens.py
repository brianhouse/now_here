import argparse
import asyncio
import secrets
import sys
from datetime import datetime, timezone
from hashlib import sha256

from pymongo.errors import DuplicateKeyError

from db import db, ensure_indexes

SCOPES = ('read', 'capture', 'process', 'write')


def digest(token):
    return sha256(token.encode()).hexdigest()


async def create(name, scopes):
    token = secrets.token_urlsafe(32)
    await ensure_indexes()
    try:
        await db.tokens.insert_one({
            '_id': name, 'hash': digest(token), 'scopes': scopes,
            'created': datetime.now(timezone.utc)})
    except DuplicateKeyError:
        sys.exit(f'{name} already has a token; revoke it first')
    print(token)


async def show():
    async for t in db.tokens.find().sort('_id'):
        print(f"{t['_id']}: {' '.join(t['scopes'])} ({t['created']:%Y-%m-%d})")


async def revoke(name):
    result = await db.tokens.delete_one({'_id': name})
    print('revoked' if result.deleted_count else f'no token for {name}')


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    add = commands.add_parser('create')
    add.add_argument('name')
    add.add_argument('scopes', nargs='+', choices=SCOPES)
    commands.add_parser('list')
    commands.add_parser('revoke').add_argument('name')
    args = parser.parse_args()
    if args.command == 'create':
        asyncio.run(create(args.name, args.scopes))
    elif args.command == 'list':
        asyncio.run(show())
    else:
        asyncio.run(revoke(args.name))


if __name__ == '__main__':
    main()
