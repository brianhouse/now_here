from pathlib import Path

import yaml
from pymongo import ASCENDING, DESCENDING, GEOSPHERE, AsyncMongoClient

config = yaml.safe_load(Path(__file__).with_name('config.yaml').read_text())
client = AsyncMongoClient(config['mongo']['uri'])
db = client[config['mongo']['database']]


async def ensure_indexes():
    await db.entries.create_index(
        [('source', ASCENDING), ('source_id', ASCENDING)], unique=True,
        partialFilterExpression={'source_id': {'$type': 'string'}})
    await db.entries.create_index([('time', DESCENDING), ('_id', DESCENDING)])
    await db.entries.create_index([('location', GEOSPHERE)])
    await db.entries.create_index('tags.name')
    await db.tokens.create_index('hash', unique=True)
