# Streaming Architecture

## Implemented transports

The streaming runtime is disabled by default (`ASTROGUARD_STREAMING_ENABLED`
defaults to `false`). The `memory` transport is process-local and volatile.
`DurableSQLiteBroker` persists queue records and is limited to one active
application process per SQLite file. The Compose stack does not include Redis,
RabbitMQ, Kafka, or another broker. Selecting the configured `kafka` transport
fails at startup because no Kafka adapter is installed.

## SQLite delivery behavior

- Publish commits a message before returning.
- A message is marked inflight before `consume` returns it.
- An acknowledgement deletes the inflight record.
- Startup resets inflight records to pending, allowing a crash before ACK to
  redeliver the message.
- A unique `(topic, event_id)` key suppresses duplicate publishes while the
  matching row remains in the queue.
- Retrying after a prior ACK is not globally deduplicated because ACK deletes
  the idempotency row.
- A consumer can execute a side effect and crash before ACK; that side effect
  may therefore be repeated. Consumers must be idempotent.

This is at-least-once redelivery within the constraints of one local SQLite
database, not distributed delivery. There is no replication, multi-process
coordination, shared consumer group, broker-level delayed retry, or durable
dead-letter guarantee. The reliability pipeline has retry/metrics tests with
the in-memory adapter; this does not prove broker outage recovery.

## Required distributed-broker work

Choose and deploy Redis Streams or RabbitMQ; add it to an isolated Compose/test
environment; define acknowledgements, retry/backoff, dead-letter policy,
idempotency retention, persistence and recovery semantics; export broker and
consumer health; and test broker/consumer restart, duplicate delivery,
poison-message, persistence and recovery cases. Do not describe the current
SQLite adapter as distributed or claim exactly-once processing.

## Verification

`backend/tests/test_phase5_11_durable_broker.py` covers local SQLite commit,
ACK, reopen/redelivery, ordering, queue-resident duplicate suppression and
capacity behavior. No Redis/RabbitMQ integration or restart test was run.
