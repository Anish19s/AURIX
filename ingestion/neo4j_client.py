import os

from neo4j import GraphDatabase


def create_neo4j_driver():
    uri = os.getenv("NEO4J_URI")
    username = os.getenv("NEO4J_USERNAME")
    password = os.getenv("NEO4J_PASSWORD")

    if not uri or not username or not password:
        raise ValueError("Missing Neo4j environment variables")

    connection_timeout = float(os.getenv("NEO4J_CONNECTION_TIMEOUT", "30"))
    max_retry_time = float(os.getenv("NEO4J_MAX_RETRY_TIME", "60"))

    driver = GraphDatabase.driver(
        uri,
        auth=(username, password),
        connection_timeout=connection_timeout,
        max_transaction_retry_time=max_retry_time,
    )

    return driver


def verify_neo4j_connection(driver):
    driver.verify_connectivity()
    print("Neo4j connection successful!")


if __name__ == "__main__":
    driver = create_neo4j_driver()

    try:
        verify_neo4j_connection(driver)
    finally:
        driver.close()

