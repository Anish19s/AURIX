from dotenv import load_dotenv
from ingestion.neo4j_client import create_neo4j_driver
from retrieval.graph_expander import expand_evidence_context

load_dotenv()

driver = create_neo4j_driver()

try:
    with driver.session() as session:
        result = session.execute_read(
            expand_evidence_context,
            "evidence_ee7cccc5873bdc9a"
        )

    print(result)

finally:
    driver.close()
