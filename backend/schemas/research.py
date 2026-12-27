from typing import Literal, Optional

from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)


class GraphNodeAttributeSchema(BaseModel):
    label: str
    value: str


class GraphNodeSchema(BaseModel):
    id: str
    label: str
    type: Literal["company", "technology", "person", "institution"]
    role_or_sector: str
    origin: str
    description: str
    attributes: list[GraphNodeAttributeSchema] = Field(default_factory=list)
    x: float
    y: float


class RelationshipClaimSchema(BaseModel):
    id: str
    statement: str
    evidence: str
    citation_index: Optional[int] = None
    evidence_id: Optional[str] = None


class GraphEdgeSchema(BaseModel):
    id: str
    source: str
    target: str
    relationship: str
    summary: str
    claims: list[RelationshipClaimSchema] = Field(default_factory=list)


class KnowledgeGraphSchema(BaseModel):
    report_id: str
    query_focus: str
    nodes: list[GraphNodeSchema] = Field(default_factory=list)
    edges: list[GraphEdgeSchema] = Field(default_factory=list)


class ReferenceSchema(BaseModel):
    index: int
    id: str
    title: str
    publisher: str
    author: str
    source_type: str
    published_at: str
    url: str
    excerpt: str
    domain: str
    evidence_ids: list[str] = Field(default_factory=list)


class EvidenceClaimSchema(BaseModel):
    claim_id: str
    description: str
    predicate: str = ""
    subject: str = ""
    object: str = ""


class EvidenceRecordSchema(BaseModel):
    evidence_id: str
    text: str
    section: Optional[str] = None
    page_number: Optional[int] = None
    evidence_type: Optional[str] = None
    score: Optional[float] = None
    rerank_score: Optional[float] = None
    retrieval_methods: list[str] = Field(default_factory=list)
    task_ids: list[str] = Field(default_factory=list)
    gap_ids: list[str] = Field(default_factory=list)
    source_id: Optional[str] = None
    source_title: Optional[str] = None
    source_url: Optional[str] = None
    citation_index: Optional[int] = None
    claims: list[EvidenceClaimSchema] = Field(default_factory=list)


class KeyFindingSchema(BaseModel):
    id: str
    title: str
    detail: str
    evidence_ids: list[str] = Field(default_factory=list)
    citation_indices: list[int] = Field(default_factory=list)
    claim_id: Optional[str] = None
    rerank_score: Optional[float] = None


class ResearchGapSchema(BaseModel):
    id: str
    gap_id: str
    missing_area: str
    research_question: str
    priority: int = 1
    status: str = "identified"
    followup_evidence_count: int = 0


class ResearchTaskSchema(BaseModel):
    task_id: str
    question: str
    priority: int = 1
    status: str = "completed"
    evidence_count: int = 0
    claim_count: int = 0


class FollowupResultSchema(BaseModel):
    gap_id: str
    research_question: str
    evidence_count: int = 0
    claim_count: int = 0
    evidence_ids: list[str] = Field(default_factory=list)
    status: str = "completed"


class InvestigationStageSchema(BaseModel):
    id: str
    label: str
    status: str
    detail: str


class ResearchProcessSchema(BaseModel):
    stages: list[InvestigationStageSchema] = Field(default_factory=list)
    tasks: list[ResearchTaskSchema] = Field(default_factory=list)
    followup_results: list[FollowupResultSchema] = Field(default_factory=list)


class ResearchResponse(BaseModel):
    report_id: str
    query: str
    status: str
    generated_at: str
    final_report: str
    key_findings: list[KeyFindingSchema] = Field(default_factory=list)
    evidences: list[EvidenceRecordSchema] = Field(default_factory=list)
    references: list[ReferenceSchema] = Field(default_factory=list)
    displayed_references: list[ReferenceSchema] = Field(default_factory=list)
    research_gaps: list[ResearchGapSchema] = Field(default_factory=list)
    research_process: ResearchProcessSchema = Field(default_factory=ResearchProcessSchema)
    knowledge_graph: KnowledgeGraphSchema
    citation_validation: dict = Field(default_factory=dict)
    semantic_validation: dict = Field(default_factory=dict)
    deterministic_findings: list[dict] = Field(default_factory=list)
    requirements: list[dict] = Field(default_factory=list)
