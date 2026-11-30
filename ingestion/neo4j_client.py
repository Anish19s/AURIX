
import os

from neo4j import GraphDatabase


def create_neo4j_driver():
    uri = os.getenv("NEO4J_URI")
    username = os.getenv("NEO4J_USERNAME")
    password = os.getenv("NEO4J_PASSWORD")

    if not uri or not username or not password:
        raise ValueError("Missing Neo4j environment variables")

    driver = GraphDatabase.driver(
        uri,
        auth=(username, password),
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

