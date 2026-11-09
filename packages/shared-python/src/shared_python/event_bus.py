"""Event bus configuration and setup utilities."""

import json
import logging
import os
from typing import Any

import boto3
from botocore.exceptions import ClientError

from shared_python.events.paper import PaperDiscoveredEvent
from shared_python.events.summarize import SummarizeRequestedEvent

logger = logging.getLogger(__name__)

# Event bus constants - shared between ingestion, api, and processing
PAPER_DISCOVERED_TOPIC = "paper-discovered"
PAPER_DISCOVERED_QUEUE = "paper-discovered-queue"

SUMMARIZE_REQUESTED_TOPIC = "summarize-requested"
SUMMARIZE_REQUESTED_QUEUE = "summarize-requested-queue"

# Default LocalStack endpoint for local development
DEFAULT_LOCALSTACK_ENDPOINT = "http://localstack:4566"


def get_endpoint_url() -> str | None:
    """Get the event bus endpoint URL from environment variable.

    Returns:
        The endpoint URL if set, None for real AWS (uses default boto3 resolution)
    """
    return os.environ.get("AWS_ENDPOINT_URL")


def get_boto3_client_kwargs() -> dict[str, Any]:
    """Get boto3 client kwargs with custom endpoint if set."""
    endpoint = get_endpoint_url()
    kwargs: dict[str, Any] = {"region_name": "us-east-1"}
    if endpoint:
        kwargs["endpoint_url"] = endpoint
        # LocalStack doesn't require real credentials, but boto3 needs something
        kwargs["aws_access_key_id"] = "test"
        kwargs["aws_secret_access_key"] = "test"
    return kwargs


def get_sns_client() -> Any:
    """Get SNS client with proper configuration."""
    return boto3.client("sns", **get_boto3_client_kwargs())


def get_sqs_client() -> Any:
    """Get SQS client with proper configuration."""
    return boto3.client("sqs", **get_boto3_client_kwargs())


def _setup_topic_and_queue(sns: Any, sqs: Any, topic_name: str, queue_name: str) -> None:
    """Helper to set up an SNS topic, SQS queue, and subscription idempotently."""
    # Create SNS topic
    topic_response = sns.create_topic(Name=topic_name)
    topic_arn = topic_response["TopicArn"]

    # Create SQS queue
    queue_response = sqs.create_queue(QueueName=queue_name)
    queue_url = queue_response["QueueUrl"]

    # Get queue ARN for subscription
    queue_attrs = sqs.get_queue_attributes(QueueUrl=queue_url, AttributeNames=["QueueArn"])
    queue_arn = queue_attrs["Attributes"]["QueueArn"]

    # Subscribe queue to topic
    try:
        sns.subscribe(
            TopicArn=topic_arn,
            Protocol="sqs",
            Endpoint=queue_arn,
            Attributes={"RawMessageDelivery": "true"},
        )
    except ClientError as e:
        logger.debug(f"Subscription already exists or failed: {e}")

    # Set queue policy to allow SNS to send messages
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "sns.amazonaws.com"},
                "Action": "sqs:SendMessage",
                "Resource": queue_arn,
                "Condition": {"ArnEquals": {"aws:SourceArn": topic_arn}},
            }
        ],
    }
    sqs.set_queue_attributes(QueueUrl=queue_url, Attributes={"Policy": json.dumps(policy)})


def setup_event_bus() -> None:
    """Create SNS topics, SQS queues, and subscriptions idempotently.

    Sets up:
    - paper-discovered topic & queue
    - summarize-requested topic & queue
    """
    sns = get_sns_client()
    sqs = get_sqs_client()

    _setup_topic_and_queue(sns, sqs, PAPER_DISCOVERED_TOPIC, PAPER_DISCOVERED_QUEUE)
    _setup_topic_and_queue(sns, sqs, SUMMARIZE_REQUESTED_TOPIC, SUMMARIZE_REQUESTED_QUEUE)


def publish_paper_discovered(event: PaperDiscoveredEvent) -> None:
    """Publish a PaperDiscoveredEvent to the SNS topic.

    Args:
        event: The PaperDiscoveredEvent to publish
    """
    sns = get_sns_client()
    sns.publish(
        TopicArn=f"arn:aws:sns:us-east-1:000000000000:{PAPER_DISCOVERED_TOPIC}",
        Message=event.model_dump_json(),
        MessageAttributes={
            "event_type": {"DataType": "String", "StringValue": "paper.discovered"},
            "event_version": {"DataType": "Number", "StringValue": str(event.event_version)},
        },
    )


def consume_paper_discovered(
    max_messages: int = 10, wait_time: int = 20
) -> list[PaperDiscoveredEvent]:
    """Consume PaperDiscoveredEvent messages from the SQS queue.

    Args:
        max_messages: Maximum number of messages to receive (1-10)
        wait_time: Long polling wait time in seconds (0-20)

    Returns:
        List of PaperDiscoveredEvent objects
    """
    sqs = get_sqs_client()
    queue_url = sqs.get_queue_url(QueueName=PAPER_DISCOVERED_QUEUE)["QueueUrl"]

    response = sqs.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=max_messages,
        WaitTimeSeconds=wait_time,
        MessageAttributeNames=["All"],
    )

    events: list[PaperDiscoveredEvent] = []
    for message in response.get("Messages", []):
        try:
            event = PaperDiscoveredEvent.model_validate_json(message["Body"])
            events.append(event)
            # Delete message after successful parsing
            sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=message["ReceiptHandle"])
        except Exception as e:
            # Log error but don't delete - let it become visible again for retry
            logger.error(f"Failed to parse message: {e}")

    return events


def publish_summarize_requested(event: SummarizeRequestedEvent) -> None:
    """Publish a SummarizeRequestedEvent to the SNS topic.

    Args:
        event: The SummarizeRequestedEvent to publish
    """
    sns = get_sns_client()
    sns.publish(
        TopicArn=f"arn:aws:sns:us-east-1:000000000000:{SUMMARIZE_REQUESTED_TOPIC}",
        Message=event.model_dump_json(),
        MessageAttributes={
            "event_type": {"DataType": "String", "StringValue": "summarize.requested"},
            "event_version": {"DataType": "Number", "StringValue": str(event.event_version)},
        },
    )


def consume_summarize_requested(
    max_messages: int = 10, wait_time: int = 20
) -> list[SummarizeRequestedEvent]:
    """Consume SummarizeRequestedEvent messages from the SQS queue.

    Args:
        max_messages: Maximum number of messages to receive (1-10)
        wait_time: Long polling wait time in seconds (0-20)

    Returns:
        List of SummarizeRequestedEvent objects
    """
    sqs = get_sqs_client()
    queue_url = sqs.get_queue_url(QueueName=SUMMARIZE_REQUESTED_QUEUE)["QueueUrl"]

    response = sqs.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=max_messages,
        WaitTimeSeconds=wait_time,
        MessageAttributeNames=["All"],
    )

    events: list[SummarizeRequestedEvent] = []
    for message in response.get("Messages", []):
        try:
            event = SummarizeRequestedEvent.model_validate_json(message["Body"])
            events.append(event)
            sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=message["ReceiptHandle"])
        except Exception as e:
            logger.error(f"Failed to parse summarize message: {e}")

    return events


def consume_raw_summarize_messages(
    max_messages: int = 10, wait_time: int = 20
) -> list[tuple[SummarizeRequestedEvent, str, str]]:
    """Consume raw SummarizeRequestedEvent messages with receipt handles for manual ack.

    Returns:
        List of tuples: (event, receipt_handle, queue_url)
    """
    sqs = get_sqs_client()
    queue_url: str = sqs.get_queue_url(QueueName=SUMMARIZE_REQUESTED_QUEUE)["QueueUrl"]

    response = sqs.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=max_messages,
        WaitTimeSeconds=wait_time,
        MessageAttributeNames=["All"],
    )

    messages: list[tuple[SummarizeRequestedEvent, str, str]] = []
    for message in response.get("Messages", []):
        try:
            event = SummarizeRequestedEvent.model_validate_json(message["Body"])
            receipt_handle: str = message["ReceiptHandle"]
            messages.append((event, receipt_handle, queue_url))
        except Exception as e:
            logger.error(f"Failed to parse raw summarize message: {e}")

    return messages


def delete_event_message(queue_url: str, receipt_handle: str) -> None:
    """Delete a processed message from an SQS queue."""
    sqs = get_sqs_client()
    sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=receipt_handle)

