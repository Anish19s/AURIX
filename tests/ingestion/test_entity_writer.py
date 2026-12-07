from ingestion.persistence.entity.entity_writer import save_entity_data


class FakeResult:
    def single(self):
        return self

    def data(self):
        return {
            "name": "NVIDIA",
            "entity_id": "company_eb22107d3d724617",
        }



class FakeTransaction:
    def __init__(self):
        self.calls = []

    def run(self, query, **parameters):
        self.calls.append({
            "query": query,
            "parameters": parameters,
        })
        return FakeResult()


def test_save_company_entity():
    tx = FakeTransaction()

    entity = {
        "name": "NVIDIA",
        "type": "Company",
        "description": "AI computing company",
    }

    result = save_entity_data(tx, entity)

    query = tx.calls[0]["query"]
    parameters = tx.calls[0]["parameters"]

    assert "MERGE (entity:company" in query
    assert "company_id: $entity_id" in query
    assert parameters["name"] == "NVIDIA"
    assert parameters["entity_id"] == "company_eb22107d3d724617"
    assert result["name"] == "NVIDIA"

    print("Entity writer mock test passed!")





def test_save_multiple_entities():
    from ingestion.persistence.entity.entity_writer import save_entities

    tx = FakeTransaction()

    entities = [
        {
            "name": "NVIDIA",
            "type": "Company",
            "description": "AI computing company",
        },
        {
            "name": "H100",
            "type": "Product",
            "description": "GPU",
        },
    ]

    saved = save_entities(tx, entities)

    assert len(tx.calls) == 2
    assert "entity:company" in tx.calls[0]["query"]
    assert "entity:product" in tx.calls[1]["query"]
    assert len(saved) == 2

    print("Batch entity writer test passed!")



if __name__ == "__main__":
    test_save_company_entity()
    test_save_multiple_entities()