# Phase 6 — Answer Generation

## Overview

Phase 6 implements the answer-generation pipeline for AURIX, transforming retrieved graph and vector search results into structured, evidence-grounded answers.

The objective is to ensure that AURIX can answer company intelligence queries using retrieved evidence while maintaining source traceability, citation validity, and factual reliability.

The pipeline uses Google Gemini 2.5 Flash for answer generation and evaluation.

## Architecture

```text
User Query
    |
    v
Phase 5: Hybrid Retrieval
    |
    v
6.1 Context Builder
    |
    v
6.2 Answer Generator
    |
    v
6.4 Answer Validator
    |
    v
6.3 Citation Generator
    |
    v
6.5 Response Formatter
    |
    v
6.6 Answer Evaluator
    |
    v
Final Response
```

## 6.1 — Context Builder

**File:** `generation/context_builder.py`

Responsible for preparing retrieved information for the LLM.

Implemented functions:

- `build_context(retrieval_result)`
  - Extracts the original query, retrieved evidence, claims, and source metadata.
  - Collects source information from expanded graph context.
  - Removes duplicate sources based on source URL.

- `format_context_for_prompt(context)`
  - Converts structured context into a readable prompt representation.
  - Separates evidence, claims, and sources.

## 6.2 — Answer Generator

**File:** `generation/answer_generator.py`

Uses Gemini 2.5 Flash to generate answers based exclusively on supplied evidence and claims.

Key capabilities:

- Evidence-grounded answer generation.
- Citation references using evidence IDs.
- Handling insufficient information.
- Avoiding unsupported statistics, dates, relationships, and conclusions.
- Identifying contradictions where supplied evidence conflicts.

The generator is instructed not to use external knowledge to fill gaps.

## 6.3 — Citation Generator

**File:** `generation/citation_generator.py`

Maps evidence IDs referenced in generated answers to their associated source metadata.

Each citation contains:

- Evidence ID
- Source title
- Source URL

This provides source traceability for generated answers.

## 6.4 — Answer Validator

**File:** `generation/answer_validator.py`

Validates citations included in generated answers.

Implemented checks:

- Extracts citation IDs from the answer.
- Verifies that each referenced evidence ID exists in the retrieved context.
- Identifies invalid citation references.

**Current limitation:** Validation checks citation existence, not whether the cited evidence semantically supports the associated statement.

## 6.5 — Response Formatter

**File:** `generation/response_formatter.py`

Converts the generated answer and citation information into a structured response.

Output structure:

```python
{
    "answer": "...",
    "citations": [...]
}
```

## 6.6 — Answer Evaluator

**File:** `generation/answer_evaluator.py`

Uses Gemini to evaluate generated answers against the original query and available evidence.

Evaluation dimensions:

1. **Relevance:** Does the answer address the user's query?
2. **Groundedness:** Are the statements supported by the supplied evidence?
3. **Completeness:** Does the answer adequately address the query?

Each dimension receives a score from 1 to 5, accompanied by an explanation.

The evaluator assesses answer quality but does not automatically repair or regenerate answers.

## Testing

Phase 6 components were tested independently using mocked LLM responses and controlled retrieval contexts.

| Component | Test file | Status |
|---|---|---|
| Context Builder | `test_context_builder.py` | Passed |
| Answer Generator | `test_answer_generator.py` | Passed |
| Citation Generator | `test_citation_generator.py` | Passed |
| Answer Validator | `test_answer_validator.py` | Passed |
| Response Formatter | `test_response_formatter.py` | Passed |
| Answer Evaluator | `test_answer_evaluator.py` | Passed |
| Generation Integration | `test_generation_pipeline.py` | Passed |

The integration test verifies the complete Phase 6 generation pipeline using mocked retrieval output and mocked Gemini responses.

It does not independently exercise the live Phase 5 retrieval pipeline.

## Known Limitations

1. Citation validation checks ID existence rather than semantic entailment.
2. Citation generation may produce duplicate source entries.
3. Invalid citations are detected but not automatically repaired.
4. Answer evaluation relies on LLM-based scoring and is not a definitive measure of factual correctness.
5. Context construction assumes expected evidence and expanded-context fields are present.
6. Answer quality remains dependent on the relevance and coverage of Phase 5 retrieval results.

