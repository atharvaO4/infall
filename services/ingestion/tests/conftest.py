"""Test configuration for ingestion integration tests."""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text

# Test database URL
TEST_DATABASE_URL = "postgresql+asyncpg://researchfeed:researchfeed@localhost:5432/researchfeed"


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    """Create a test engine with no pooling."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        pool_pre_ping=False,
        poolclass=None,  # No pooling - fresh connection each time
    )
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(test_engine):
    """Provide a database session for tests."""
    async_session_maker = async_sessionmaker(test_engine, expire_on_commit=False)
    async with async_session_maker() as session:
        yield session


@pytest.fixture(scope="session")
def check_services():
    """Verify required services are available."""
    import asyncpg
    try:
        conn = asyncpg.connect(
            host="localhost",
            port=5432,
            user="researchfeed",
            password="researchfeed",
            database="researchfeed",
        )
        conn.close()
    except Exception as e:
        pytest.skip(f"Postgres not available: {e}")
    
    import boto3
    try:
        client = boto3.client(
            "sns",
            endpoint_url="http://localhost:4566",
            region_name="us-east-1",
            aws_access_key_id="test",
            aws_secret_access_key="test",
        )
        client.list_topics()
    except Exception as e:
        pytest.skip(f"LocalStack not available: {e}")