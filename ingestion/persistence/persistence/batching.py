import logging
import os
import time
from itertools import islice

logger = logging.getLogger(__name__)

PERSISTENCE_BATCH_SIZE = int(os.getenv("PERSISTENCE_BATCH_SIZE", "50"))
PERSISTENCE_TX_TIMEOUT = float(os.getenv("PERSISTENCE_TX_TIMEOUT", "120"))


def batched(items: list, batch_size: int | None = None):
    size = batch_size or PERSISTENCE_BATCH_SIZE
    if size < 1:
        raise ValueError("Persistence batch size must be at least 1")
    iterator = iter(items)
    while batch := list(islice(iterator, size)):
        yield batch


def execute_batches(driver, callback, records: list, stage: str,
                    batch_size: int | None = None, extra_args: tuple = ()) -> list:
    """Execute bounded write transactions and return all callback results."""
    if not isinstance(records, list):
        raise TypeError(f"{stage} records must be a list")

    batches = list(batched(records, batch_size))
    if not batches:
        logger.info("[Neo4j] %s: no records", stage)
        return []

    logger.info("[Neo4j] %s: starting, %s records in %s batches", stage, len(records), len(batches))
    saved = []
    stage_started = time.monotonic()

    for index, batch in enumerate(batches, start=1):
        batch_started = time.monotonic()
        try:
            with driver.session() as session:
                batch_saved = session.execute_write(
                    callback,
                    batch,
                    *extra_args,
                    timeout=PERSISTENCE_TX_TIMEOUT,
                )
            saved.extend(batch_saved if isinstance(batch_saved, list) else [batch_saved])
            duration = time.monotonic() - batch_started
            logger.info("[Neo4j] %s: batch %s/%s completed (%s records, %.3fs)",
                        stage, index, len(batches), len(batch), duration)
        except Exception as exc:
            logger.exception("[Neo4j] %s: batch %s/%s failed", stage, index, len(batches))
            raise RuntimeError(
                f"{stage} batch {index}/{len(batches)} failed: {exc}"
            ) from exc

    logger.info("[Neo4j] %s: completed (%s records, %.3fs)",
                stage, len(saved), time.monotonic() - stage_started)
    return saved
