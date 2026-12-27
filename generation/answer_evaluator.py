import json


def evaluate_answer(client, query: str, context: dict, answer: str) -> dict:
    """Evaluate a generated answer on five quality dimensions.

    Parameters
    ----------
    client : LLM client with a ``models.generate_content`` method.
    query : str
        The original user research query.
    context : dict
        May contain:
        - "evidences" : list[dict] — retrieved evidence records (id, text, source).
        - "requirements" : list[dict] — research requirements (req_id, description).
        - "evidence_lookup" : dict[str, dict] — evidence_id -> evidence record.
    answer : str
        The generated research report to evaluate.

    Returns
    -------
    dict
        {
            "relevance": int (1-5),
            "groundedness": int (1-5),
            "coverage": int (1-5),
            "depth": int (1-5),
            "completeness": int (1-5),
            "weaknesses": list[str],
            "explanation": str,
        }
    """
    requirements = context.get("requirements") or []
    evidence_lookup = context.get("evidence_lookup") or {}
    evidences = context.get("evidences") or []

    # Build requirements section (bounded to keep prompt small).
    req_section = ""
    if requirements:
        req_lines = []
        for req in requirements[:15]:  # Bound to 15 requirements
            rid = req.get("req_id", "unknown")
            desc = req.get("description", "")
            req_lines.append(f"  - {rid}: {desc}")
        req_section = "RESEARCH REQUIREMENTS:\n" + "\n".join(req_lines) + "\n\n"

    # Build evidence section (bounded to 20 items to keep prompt small).
    ev_section = ""
    if evidences:
        ev_lines = []
        for ev in evidences[:20]:  # Bound to 20 evidence items
            eid = ev.get("evidence_id", "unknown")
            text = ev.get("text", "")
            source = ev.get("source_title") or ev.get("source_url", "")
            ev_lines.append(f"  [{eid}] {text} (source: {source})")
        ev_section = "AVAILABLE EVIDENCE:\n" + "\n".join(ev_lines) + "\n\n"

    prompt = f"""
        You are an independent evaluator for AURIX, an evidence-grounded company
        intelligence system.

        Evaluate the generated answer using ONLY the supplied query, evidence,
        and research requirements. Do not use external knowledge.

        USER QUERY:
        {query}

        {req_section}{ev_section}GENERATED ANSWER:
        {answer}

        Evaluate the answer on these five dimensions:

        1. RELEVANCE (1-5):
        Does the answer directly address the user's query?

        2. GROUNDEDNESS (1-5):
        Are all factual claims in the answer supported by the available evidence?
        Penalize invented facts, unsupported figures, dates, and relationships.

        3. COVERAGE (1-5):
        Does the answer address every research requirement with substantive
        factual discussion supported by evidence?

        4. DEPTH (1-5):
        Does the answer provide analytical depth (comparisons, implications,
        limitations) rather than just listing facts? Are there specific figures,
        metrics, and details?

        5. COMPLETENESS (1-5):
        Does the answer cover all important information available in the
        evidence that is relevant to the query? Are there significant gaps?

        SCORING:
        1 = Very poor
        2 = Poor
        3 = Adequate
        4 = Good
        5 = Excellent

        Return ONLY valid JSON in this exact structure:
        {{
            "relevance": 1,
            "groundedness": 1,
            "coverage": 1,
            "depth": 1,
            "completeness": 1,
            "weaknesses": ["specific actionable weakness 1", "specific actionable weakness 2"],
            "explanation": "Brief explanation of the scores."
        }}

        All five scores must be integers between 1 and 5.
        Weaknesses should be specific and actionable (e.g. "Missing evidence for
        requirement R2", "Unsupported claim about revenue figures", "No analytical
        comparison between competitors").
        Do not use external knowledge.
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )

    try:
        return json.loads(response.text)
    except (json.JSONDecodeError, TypeError, AttributeError):
        # Evaluation is diagnostic-only. A malformed provider response must
        # not fail the research workflow; return an explicit unavailable
        # result and let the caller continue.
        return {
            "status": "unavailable",
            "error": "answer evaluator returned malformed or empty JSON",
            "scores": {},
            "weaknesses": [],
        }
