"""
Redis Streams Event Bus for Job Application Ecosystem.
Provides robust at-least-once message delivery, consumer group coordination,
auto-claim of messages from dead/crashed consumers, and dead-letter queue (DLQ) support.
"""

import json
import logging
import os
import time
from typing import Dict, Any, List, Optional, Tuple
import redis

from .config import get_redis_url

logger = logging.getLogger("RedisEventBus")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Standard Stream and Group Constants
STREAM_PIPELINE = "stream:job_pipeline"
STREAM_DLQ = "stream:job_pipeline:dlq"

GROUP_FILTER = "group:filter_agent"
GROUP_ENRICHMENT = "group:enrichment_system"
GROUP_RESUME = "group:resume_tailor_agent"
GROUP_COLD_MAIL = "group:cold_mailer_agent"
GROUP_APPLICATION = "group:application_agent"

# Event Types
EVENT_JOB_SCRAPED = "job.scraped"
EVENT_JOB_APPROVED = "job.approved"
EVENT_JOB_REJECTED = "job.rejected"
EVENT_JOB_ENRICHED = "job.enriched"
EVENT_RESUME_TAILORED = "resume.tailored"
EVENT_COLD_MAIL_DRAFTED = "cold_mail.drafted"
EVENT_APPLICATION_SUBMITTED = "application.submitted"


class RedisEventBus:
    """Enterprise-grade Redis Streams event bus."""

    def __init__(self, redis_url: Optional[str] = None):
        self.redis_url = redis_url or get_redis_url()
        self._client: Optional[redis.Redis] = None

    @property
    def client(self) -> redis.Redis:
        """Lazily initializes the Redis client."""
        if self._client is None:
            self._client = redis.Redis.from_url(
                self.redis_url,
                decode_responses=True,
                socket_timeout=15,
                socket_connect_timeout=10,
                retry_on_timeout=True
            )
        return self._client

    def ping(self) -> bool:
        """Verifies Redis connection health."""
        try:
            return bool(self.client.ping())
        except Exception as e:
            logger.error("Redis ping failed: %s", e)
            return False

    def ensure_group(self, stream: str = STREAM_PIPELINE, group: str = GROUP_FILTER) -> None:
        """Creates consumer group on stream if not already existing."""
        try:
            self.client.xgroup_create(stream, group, id="0", mkstream=True)
            logger.info("Created consumer group '%s' on stream '%s'", group, stream)
        except redis.exceptions.ResponseError as e:
            if "BUSYGROUP" in str(e):
                pass  # Group already exists
            else:
                logger.warning("Error creating group '%s' on '%s': %s", group, stream, e)

    def publish(
        self,
        event_type: str,
        data: Dict[str, Any],
        stream: str = STREAM_PIPELINE,
        dedup_window_seconds: int = 180
    ) -> Optional[str]:
        """
        Publishes an event to the Redis stream.
        Optional de-duplication prevents duplicate processing of same job event within the window.
        """
        job_id = data.get("job_id")
        if job_id and dedup_window_seconds > 0:
            dedup_key = f"dedup:{event_type}:{job_id}"
            is_new = self.client.set(dedup_key, "1", ex=dedup_window_seconds, nx=True)
            if not is_new:
                logger.info("Skipping duplicate publish of '%s' for job %s (within dedup window)", event_type, job_id)
                return None

        fields = {
            "event_type": event_type,
            "job_id": str(job_id or ""),
            "payload": json.dumps(data),
            "attempts": "0",
            "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        }

        msg_id = self.client.xadd(stream, fields)
        logger.info("Published [%s] for job %s -> stream '%s' (msg_id: %s)", event_type, job_id, stream, msg_id)
        return msg_id

    def read_next_event(
        self,
        group: str,
        consumer: str,
        stream: str = STREAM_PIPELINE,
        auto_claim_idle_ms: int = 60000,
        block_ms: int = 2000
    ) -> Optional[Tuple[str, str, Dict[str, Any], int]]:
        """
        Reads next event for this consumer group.
        1. Checks PEL via XAUTOCLAIM for dead worker recovery (idle > 60s).
        2. If none recovered, reads next incoming event via XREADGROUP.
        Returns: (message_id, event_type, payload_dict, attempts)
        """
        self.ensure_group(stream, group)

        # 1. Check for abandoned messages from crashed consumers
        try:
            claim_res = self.client.xautoclaim(
                stream,
                group,
                consumer,
                min_idle_time=auto_claim_idle_ms,
                start_id="0-0",
                count=1
            )
            # xautoclaim returns (next_start_id, [(msg_id, fields), ...], [deleted_ids])
            if claim_res and len(claim_res) >= 2 and claim_res[1]:
                reclaimed_msg = claim_res[1][0]
                msg_id, fields = reclaimed_msg
                logger.warning("Consumer '%s' auto-claimed abandoned message %s from group '%s'", consumer, msg_id, group)
                return self._parse_stream_message(msg_id, fields)
        except Exception as e:
            logger.debug("xautoclaim check exception: %s", e)

        # 2. Read new message
        try:
            entries = self.client.xreadgroup(
                groupname=group,
                consumername=consumer,
                streams={stream: ">"},
                count=1,
                block=block_ms
            )
            if entries:
                stream_name, messages = entries[0]
                if messages:
                    msg_id, fields = messages[0]
                    return self._parse_stream_message(msg_id, fields)
        except Exception as e:
            logger.error("Error reading stream '%s' in group '%s': %s", stream, group, e)

        return None

    def _parse_stream_message(self, msg_id: str, fields: Dict[str, str]) -> Tuple[str, str, Dict[str, Any], int]:
        event_type = fields.get("event_type", "unknown")
        raw_payload = fields.get("payload", "{}")
        try:
            payload = json.loads(raw_payload)
        except Exception:
            payload = {"raw": raw_payload}
        attempts = int(fields.get("attempts", "0")) + 1
        return (msg_id, event_type, payload, attempts)

    def ack(self, group: str, message_id: str, stream: str = STREAM_PIPELINE) -> None:
        """Acknowledges successful processing of a message."""
        try:
            self.client.xack(stream, group, message_id)
            logger.debug("Acknowledged message %s from group '%s'", message_id, group)
        except Exception as e:
            logger.error("Failed to ACK message %s: %s", message_id, e)

    def handle_failure(
        self,
        group: str,
        message_id: str,
        event_type: str,
        payload: Dict[str, Any],
        attempts: int,
        error: Exception,
        max_attempts: int = 3,
        stream: str = STREAM_PIPELINE
    ) -> None:
        """
        Handles worker failure:
        If attempts < max_attempts, increments attempt count and leaves in PEL for retry.
        If attempts >= max_attempts, routes to Dead-Letter Queue (DLQ) and ACKs original.
        """
        err_msg = str(error)
        logger.warning(
            "Event failure in group '%s' for message %s (attempt %d/%d): %s",
            group, message_id, attempts, max_attempts, err_msg
        )

        if attempts >= max_attempts:
            logger.error("Moving message %s to Dead-Letter Queue (DLQ): exceeded %d attempts", message_id, max_attempts)
            dlq_fields = {
                "original_stream": stream,
                "original_group": group,
                "original_id": message_id,
                "event_type": event_type,
                "payload": json.dumps(payload),
                "total_attempts": str(attempts),
                "error": err_msg[:500],
                "failed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            }
            try:
                self.client.xadd(STREAM_DLQ, dlq_fields)
                # Acknowledge original so it does not block the group
                self.client.xack(stream, group, message_id)
                self.client.xdel(stream, message_id)
            except Exception as ex:
                logger.error("Failed to send message %s to DLQ: %s", message_id, ex)

    def get_queue_stats(self) -> Dict[str, Any]:
        """Returns live metrics for streams and consumer groups."""
        try:
            stream_len = self.client.xlen(STREAM_PIPELINE)
        except Exception:
            stream_len = 0
        try:
            dlq_len = self.client.xlen(STREAM_DLQ)
        except Exception:
            dlq_len = 0

        groups_info = []
        try:
            groups = self.client.xinfo_groups(STREAM_PIPELINE)
            for g in groups:
                groups_info.append({
                    "name": g.get("name"),
                    "pending": g.get("pending", 0),
                    "consumers": g.get("consumers", 0),
                    "last_delivered_id": g.get("last-delivered-id"),
                    "lag": g.get("lag", 0)
                })
        except Exception as e:
            logger.warning("Could not read xinfo_groups: %s", e)

        return {
            "stream_length": stream_len,
            "dlq_length": dlq_len,
            "groups": groups_info,
            "healthy": self.ping()
        }


# Global singleton instance
event_bus = RedisEventBus()
