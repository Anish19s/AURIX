from ingestion.persistence.claim.claim_writer import save_claims


def save_document_claims(driver, extracted_document):
        if not isinstance(extracted_document, dict):
            raise TypeError("Extracted document must be a dictionary")

        extraction = extracted_document.get("extraction")

        if not isinstance(extraction, dict):
            raise ValueError("Extraction results must be a dict")

        res_chunks = extraction.get("results")

        if not isinstance(res_chunks, list):
            raise ValueError("Extraction results must be a list")

        all_claims=[]
        all_entities=[]

        for chunk in res_chunks:
            if not isinstance(chunk,dict):
                raise ValueError("chunk result must be a dict")

            entities=chunk.get("entities",[])
            claims=chunk.get("claims",[])

            if not isinstance(entities,list):
                raise ValueError("Entities must be a list")

            if not isinstance(claims,list):
                raise ValueError("Claims must be a list")

            
            all_claims.extend(chunk.get("claims",[]))
            all_entities.extend(chunk.get("entities",[]))

        if not all_claims or not all_entities:
            return []

        with driver.session() as session:
            saved_claims = session.execute_write(
                save_claims,
                all_claims,
                all_entities,
            )

        return saved_claims