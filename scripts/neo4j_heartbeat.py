import logging

from ingestion.neo4j_client import create_neo4j_driver

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    driver = create_neo4j_driver()

    try:
        driver.verify_connectivity()

        with driver.session() as session:
            session.run("RETURN 1 AS heartbeat").consume()

        logger.info("Neo4j heartbeat successful.")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
