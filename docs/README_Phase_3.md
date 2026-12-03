# AURIX — Phase 3: PDF Ingestion and Chunking Pipeline

## Objective
Build the document-ingestion foundation needed to bring external reports and presentations into AURIX in a repeatable, traceable format.

## What was built

- Set up the ingestion and dataset structure, including modules for collection, parsing, extraction, and pipelines, plus raw and processed dataset directories.
- Implemented PDF downloading/collection using `requests`.
- Implemented PDF parsing with **PyMuPDF** to extract text and page-level metadata.
- Added text-cleaning utilities to normalize extracted PDF text.
- Built a PDF ingestion pipeline that brings these steps together.
- Added SHA-256 document identification and a processed-document registry at `datasets/processed/document_registry.json` to track documents and avoid treating the same file as a new document.
- Added chunking with page metadata. The implementation uses chunks of approximately **1,200 characters** and retains page/chunk metadata so extracted information can later be traced back to its location in the source document.
- Added an empty-page guard and ingestion status handling for downloaded, processing, processed, and failed documents.
- Added tests for PDF ingestion and chunking.

## Main technologies

- Python
- PyMuPDF
- `requests`
- SHA-256 hashing
- `pytest`

## Outcome

Phase 3 produces cleaned, page-aware, traceable text chunks from PDFs. These chunks form the input to the extraction pipeline built in Phase 4.

## Not part of this phase

Entity/relationship/claim extraction with Gemini, Neo4j persistence of extracted document content, vector embeddings, retrieval, and answer generation were not Phase 3 deliverables.
