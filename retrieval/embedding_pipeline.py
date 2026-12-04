from retrieval.embedding_client import generate_embedding

def fetch_unembedded_evidence(tx) -> list:

    query='''
        MATCH (evidence:evidence)
        WHERE evidence.embedding is NULL

        RETURN 
            evidence.evidence_id as evidence_id,
            evidence.text as text
    '''

    result=tx.run(query)

    return result.data()

def save_evidence_embedding(tx, evidence_id: str, embedding: list) -> None:
    query='''
        MATCH (evidence:evidence)
        WHERE evidence.evidence_id=$evidence_id

        SET
            evidence.embedding=$embedding
    '''

    result=tx.run(query,evidence_id=evidence_id,embedding=embedding)


def embed_all_evidence(driver, client) -> dict:

    fin=[]
    failed,proc=0,0

    with driver.session() as session:
        fin=session.execute_read(fetch_unembedded_evidence)

        for f in fin:
            try:
                embedding=generate_embedding(client,f["text"])
                session.execute_write(save_evidence_embedding,f["evidence_id"],embedding)
                proc+=1
            except Exception as e:
                failed+=1
                print(f"Failed: {f['evidence_id']}: {e}")


    return {
        "processed": proc,
        "failed": failed
    }

            