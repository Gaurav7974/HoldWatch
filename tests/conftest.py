import os
from contextlib import closing
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from stockhold.store import Database


@pytest.fixture
def database_url(tmp_path):
    target = os.environ.get("TEST_DATABASE_URL")
    if not target:
        yield f"sqlite:///{tmp_path / 'test.db'}"
        return

    url = make_url(target)
    if url.drivername != "postgresql+psycopg":
        pytest.fail("TEST_DATABASE_URL must use postgresql+psycopg")
    schema = f"holdwatch_{uuid4().hex}"
    admin = create_engine(url)
    try:
        with admin.begin() as conn:
            conn.execute(CreateSchema(schema))
        try:
            yield url.update_query_dict({"options": f"-c search_path={schema}"})
        finally:
            with admin.begin() as conn:
                conn.execute(DropSchema(schema, cascade=True))
    finally:
        admin.dispose()


@pytest.fixture
def db(database_url):
    with closing(Database(database_url)) as database:
        yield database
