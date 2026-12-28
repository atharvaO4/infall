"""Integration tests for processing service - event bus smoke test."""

import asyncio
import os
import pytest
import pytest_asyncio
from shared_python.event_bus import (
    PAPER_DISCOVERED_QUEUE,
    consume_paper_discovered,
    get_sqs_client,
    publish_paper_discovered,
    setup_event_bus,
)
from shared_python.events.paper import PaperDiscoveredEvent

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session", autouse=True)
def require_localstack():
    """Require LocalStack for integration tests - skip if not available."""
    if not os.environ.get("AWS_ENDPOINT_URL"):
        pytest.skip("Integration tests require AWS_ENDPOINT_URL (LocalStack)")
    
    # Verify LocalStack is actually reachable
    import boto3
    try:
        client = boto3.client(
            "sns",
            endpoint_url=os.environ["AWS_ENDPOINT_URL"],
            region_name="us-east-1",
            aws_access_key_id="test",
            aws_secret_access_key="test",
        )
        client.list_topics()
    except Exception as e:
        pytest.skip(f"LocalStack not available: {e}")


@pytest_asyncio.fixture(autouse=True)
async def purge_queue():
    """Purge the queue before each test to ensure clean state."""
    setup_event_bus()
    sqs = get_sqs_client()
    queue_url = sqs.get_queue_url(QueueName=PAPER_DISCOVERED_QUEUE)["QueueUrl"]
    sqs.purge_queue(QueueUrl=queue_url)
    # Wait a bit for purge to complete
    await asyncio.sleep(0.5)


@pytest.mark.asyncio
async def test_event_bus_setup_idempotent():
    """Test that setup_event_bus is idempotent."""
    # Call multiple times - should not error
    setup_event_bus()
    setup_event_bus()
    setup_event_bus()
    
    # Verify topic and queue exist
    import boto3
    sns = boto3.client(
        "sns",
        endpoint_url=os.environ["AWS_ENDPOINT_URL"],
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    sqs = boto3.client(
        "sqs",
        endpoint_url=os.environ["AWS_ENDPOINT_URL"],
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    
    topics = sns.list_topics()["Topics"]
    topic_arns = [t["TopicArn"] for t in topics]
    assert any("paper-discovered" in arn for arn in topic_arns)
    
    queues = sqs.list_queues()["QueueUrls"]
    assert any("paper-discovered-queue" in url for url in queues)


@pytest.mark.asyncio
async def test_publish_and_consume_event():
    """Smoke test: publish a PaperDiscoveredEvent and consume it."""
    # Ensure event bus is set up
    setup_event_bus()
    
    # Create a test event
    event = PaperDiscoveredEvent(
        arxiv_id="2609.77777v1",
        title="Smoke Test Paper",
        authors=["Smoke Test Author"],
        abstract="This is a smoke test for the event bus.",
        categories=["cs.AI", "cs.LG"],
        submitted_date="2026-09-19T12:00:00+00:00",
        pdf_url="https://arxiv.org/pdf/2609.77777v1.pdf",
    )
    
    # Publish
    publish_paper_discovered(event)
    
    # Consume with retries (message may take a moment to appear)
    received = []
    for attempt in range(5):
        events = consume_paper_discovered(max_messages=10, wait_time=5)
        if events:
            received = events
            break
        await asyncio.sleep(1)
    
    # Verify we received the event
    assert len(received) == 1
    received_event = received[0]
    
    # Verify all fields match
    assert received_event.arxiv_id == "2609.77777v1"
    assert received_event.title == "Smoke Test Paper"
    assert received_event.authors == ["Smoke Test Author"]
    assert received_event.abstract == "This is a smoke test for the event bus."
    assert received_event.categories == ["cs.AI", "cs.LG"]
    assert received_event.pdf_url == "https://arxiv.org/pdf/2609.77777v1.pdf"
    assert received_event.event_version == 1


@pytest.mark.asyncio
async def test_multiple_events_consumed_in_order():
    """Test consuming multiple events."""
    setup_event_bus()
    
    # Publish multiple events
    events_to_publish = [
        PaperDiscoveredEvent(
            arxiv_id=f"2609.6666{i}v1",
            title=f"Batch Test Paper {i}",
            authors=[f"Author {i}"],
            abstract=f"Abstract {i}",
            categories=["cs.AI"],
            submitted_date="2026-09-19T12:00:00+00:00",
            pdf_url=f"https://arxiv.org/pdf/2609.6666{i}v1.pdf",
        )
        for i in range(3)
    ]
    
    for event in events_to_publish:
        publish_paper_discovered(event)
    
    # Consume all
    received = []
    for attempt in range(10):
        events = consume_paper_discovered(max_messages=10, wait_time=3)
        if events:
            received.extend(events)
            if len(received) >= 3:
                break
        await asyncio.sleep(1)
    
    assert len(received) == 3
    
    # Verify all arxiv_ids present
    received_ids = {e.arxiv_id for e in received}
    expected_ids = {f"2609.6666{i}v1" for i in range(3)}
    assert received_ids == expected_ids

@pytest.mark.asyncio
async def test_reserve_llm_call_enforces_daily_cap() -> None:
    """The shared llm_usage counter grants exactly `cap` calls per UTC day."""
    from sqlalchemy import Date, func, select, update
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from infall_processing.database import LlmUsage, get_database_url, reserve_llm_call

    engine = create_async_engine(get_database_url(), poolclass=NullPool)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    today = func.timezone("UTC", func.now()).cast(Date)
    try:
        async with session_maker() as session:
            before = (
                await session.execute(select(LlmUsage.calls).where(LlmUsage.day == today))
            ).scalar() or 0
            cap = before + 2
            assert await reserve_llm_call(session, cap) is True
            assert await reserve_llm_call(session, cap) is True
            assert await reserve_llm_call(session, cap) is False
            assert await reserve_llm_call(session, 0) is False

            after = (
                await session.execute(select(LlmUsage.calls).where(LlmUsage.day == today))
            ).scalar_one()
            assert after == before + 2

            # Give back the two test reservations so real usage is unaffected.
            await session.execute(
                update(LlmUsage).where(LlmUsage.day == today).values(calls=before)
            )
            await session.commit()
    finally:
        await engine.dispose()
