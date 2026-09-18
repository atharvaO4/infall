"""Event bus configuration and setup utilities."""

import os
from typing import Optional

import boto3
from botocore.config import Config


# Event bus constants - shared between ingestion and processing
PAPER_DISCOVERED_TOPIC = "paper-discovered"
PAPER_DISCOVERED_QUEUE = "paper-discovered-queue"

# Default LocalStack endpoint for local development
DEFAULT_LOCALSTACK_ENDPOINT = "http://localstack:4566"


def get_endpoint_url() -> Optional[str]:
    """
    Get the event bus endpoint URL from environment variable.
    
    Returns:
        The endpoint URL if set, None for real AWS (uses default boto3 resolution)
    """
    return os.environ.get("AWS_ENDPOINT_URL")


def get_boto3_client_kwargs() -> dict:
    """Get boto3 client kwargs with custom endpoint if set."""
    endpoint = get_endpoint_url()
    kwargs = {"region_name": "us-east-1"}
    if endpoint:
        kwargs["endpoint_url"] = endpoint
        # LocalStack doesn't require real credentials, but boto3 needs something
        kwargs["aws_access_key_id"] = "test"
        kwargs["aws_secret_access_key"] = "test"
    return kwargs


def get_sns_client():
    """Get SNS client with proper configuration."""
    return boto3.client("sns", **get_boto3_client_kwargs())


def get_sqs_client():
    """Get SQS client with proper configuration."""
    return boto3.client("sqs", **get_boto3_client_kwargs())


def setup_event_bus() -> None:
    """
    Create SNS topic, SQS queue, and subscription idempotently.
    
    This is safe to call concurrently from multiple services because:
    - SNS CreateTopic is idempotent (returns existing topic ARN if topic exists)
    - SQS CreateQueue is idempotent (returns existing queue URL if queue exists)
    - SNS Subscribe is idempotent for the same endpoint/protocol combination
    
    No local check-then-create race condition - relies entirely on AWS API idempotency.
    """
    sns = get_sns_client()
    sqs = get_sqs_client()
    
    # Create SNS topic (idempotent)
    topic_response = sns.create_topic(Name=PAPER_DISCOVERED_TOPIC)
    topic_arn = topic_response["TopicArn"]
    
    # Create SQS queue (idempotent)
    queue_response = sqs.create_queue(QueueName=PAPER_DISCOVERED_QUEUE)
    queue_url = queue_response["QueueUrl"]
    
    # Get queue ARN for subscription
    queue_attrs = sqs.get_queue_attributes(
        QueueUrl=queue_url,
        AttributeNames=["QueueArn"]
    )
    queue_arn = queue_attrs["Attributes"]["QueueArn"]
    
    # Subscribe queue to topic (idempotent for same endpoint/protocol)
    try:
        sns.subscribe(
            TopicArn=topic_arn,
            Protocol="sqs",
            Endpoint=queue_arn,
            Attributes={
                "RawMessageDelivery": "true"
            }
        )
    except Exception:
        # Subscription may already exist - that's fine
        pass
    
    # Set queue policy to allow SNS to send messages
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "sns.amazonaws.com"},
                "Action": "sqs:SendMessage",
                "Resource": queue_arn,
                "Condition": {
                    "ArnEquals": {"aws:SourceArn": topic_arn}
                }
            }
        ]
    }
    
    import json
    sqs.set_queue_attributes(
        QueueUrl=queue_url,
        Attributes={"Policy": json.dumps(policy)}
    )


def publish_paper_discovered(event: "PaperDiscoveredEvent") -> None:
    """
    Publish a PaperDiscoveredEvent to the SNS topic.
    
    Args:
        event: The PaperDiscoveredEvent to publish
    """
    sns = get_sns_client()
    sns.publish(
        TopicArn=f"arn:aws:sns:us-east-1:000000000000:{PAPER_DISCOVERED_TOPIC}",
        Message=event.model_dump_json(),
        MessageAttributes={
            "event_type": {
                "DataType": "String",
                "StringValue": "paper.discovered"
            },
            "event_version": {
                "DataType": "Number",
                "StringValue": str(event.event_version)
            }
        }
    )


def consume_paper_discovered(max_messages: int = 10, wait_time: int = 20) -> list["PaperDiscoveredEvent"]:
    """
    Consume PaperDiscoveredEvent messages from the SQS queue.
    
    Args:
        max_messages: Maximum number of messages to receive (1-10)
        wait_time: Long polling wait time in seconds (0-20)
    
    Returns:
        List of PaperDiscoveredEvent objects
    """
    from shared_python.events.paper import PaperDiscoveredEvent
    
    sqs = get_sqs_client()
    queue_url = sqs.get_queue_url(QueueName=PAPER_DISCOVERED_QUEUE)["QueueUrl"]
    
    response = sqs.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=max_messages,
        WaitTimeSeconds=wait_time,
        MessageAttributeNames=["All"]
    )
    
    events = []
    for message in response.get("Messages", []):
        try:
            event = PaperDiscoveredEvent.model_validate_json(message["Body"])
            events.append(event)
            # Delete message after successful parsing
            sqs.delete_message(
                QueueUrl=queue_url,
                ReceiptHandle=message["ReceiptHandle"]
            )
        except Exception as e:
            # Log error but don't delete - let it become visible again for retry
            print(f"Failed to parse message: {e}")
    
    return events