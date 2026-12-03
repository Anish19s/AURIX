def save_source(tx, prepared_source: dict) -> dict:
    query="""
        MERGE (source:source {source_id:$source_id})

        ON CREATE SET
            source.source_id=$source_id,
            source.url=$url,
            source.title=$title,
            source.source_type=$type,
            source.publisher=$pub,
            source.accessed_at=$acc

        RETURN 
            source.source_id AS source_id,
            source.url AS url,
            source.title AS title,
            source.source_type AS soruce_type,
            source.publisher AS publisher,
            source.accessed_at AS accessed_at
    """

    result=tx.run(query,source_id=prepared_source.get("source_id"),url=prepared_source.get("url"),
    title=prepared_source.get("title"),type=prepared_source.get("source_type"),
    pub=prepared_source.get("publisher"),acc=prepared_source.get("accessed_at")
    )
    record=result.single()
    if record is None:
        raise ValueError("Source could not be saved")

    return record.data()