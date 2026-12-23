export type EntityType = 'company' | 'technology' | 'person' | 'institution';

export interface RelationshipClaim {
  id: string;
  statement: string;
  evidence: string;
  citationIndex: number;
  evidenceId?: string;
}

export interface GraphNode {
  id: string;
  label: string;
  type: EntityType;
  roleOrSector: string;
  origin: string;
  description: string;
  attributes: Array<{ label: string; value: string }>;
  x: number;
  y: number;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relationship: string;
  summary: string;
  claims: RelationshipClaim[];
}

export interface QueryKnowledgeGraph {
  reportId: string;
  queryFocus: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface ResearchReference {
  index: number;
  id: string;
  title: string;
  publisher: string;
  author: string;
  sourceType: string;
  publishedAt: string;
  url: string;
  excerpt: string;
  domain: string;
  evidenceIds?: string[];
}

export interface NarrativeSegment {
  text: string;
  citations?: number[];
}

export interface ClaimEvidenceItem {
  id: string;
  claim: string;
  evidence: string;
  citationIndices: number[];
}

export interface ResearchSubsection {
  id: string;
  title: string;
  paragraphs: NarrativeSegment[][];
  claims: ClaimEvidenceItem[];
}

export interface ResearchSection {
  id: string;
  number: string;
  title: string;
  highlightedFinding?: {
    label: string;
    text: string;
    citations?: number[];
  };
  subsections: ResearchSubsection[];
}

export interface ResearchGap {
  id: string;
  topic: string;
  detail: string;
  missingEvidenceType: string;
  priority?: number;
  status?: string;
  followupEvidenceCount?: number;
}

export interface EvidenceClaim {
  claimId: string;
  description: string;
  predicate: string;
  subject: string;
  object: string;
}

export interface EvidenceRecord {
  evidenceId: string;
  text: string;
  section?: string | null;
  pageNumber?: number | null;
  evidenceType?: string | null;
  score?: number | null;
  rerankScore?: number | null;
  retrievalMethods: string[];
  taskIds: string[];
  gapIds: string[];
  sourceId?: string | null;
  sourceTitle?: string | null;
  sourceUrl?: string | null;
  citationIndex?: number | null;
  claims: EvidenceClaim[];
}

export interface InvestigationStage {
  id: string;
  label: string;
  status: string;
  detail: string;
}

export interface ResearchTaskItem {
  taskId: string;
  question: string;
  priority: number;
  status: string;
  evidenceCount: number;
  claimCount: number;
}

export interface FollowupResultItem {
  gapId: string;
  researchQuestion: string;
  evidenceCount: number;
  claimCount: number;
  evidenceIds: string[];
  status: string;
}

export interface ResearchProcess {
  stages: InvestigationStage[];
  tasks: ResearchTaskItem[];
  followupResults: FollowupResultItem[];
}

export interface ResearchReport {
  id: string;
  query: string;
  title: string;
  subtitle: string;
  generatedAt: string;
  coverageWindow: string;
  executiveSummary: NarrativeSegment[];
  keyFindings: Array<{
    id: string;
    title: string;
    detail: string;
    citationIndices: number[];
    evidenceIds?: string[];
    rerankScore?: number | null;
  }>;
  sections: ResearchSection[];
  researchGaps: ResearchGap[];
  references: ResearchReference[];
  displayedReferences?: ResearchReference[];
  knowledgeGraph: QueryKnowledgeGraph;
  rawReport?: string;
  evidenceRecords?: EvidenceRecord[];
  researchProcess?: ResearchProcess;
  // Stage 4A: auditability fields preserved from the API response.
  citation_validation?: Record<string, unknown>;
  semantic_validation?: Record<string, unknown>;
  deterministic_findings?: Array<Record<string, unknown>>;
}

export interface ExampleQuery {
  id: string;
  title: string;
  query: string;
  category: string;
}

export interface ConversationExchange {
  id: string;
  query: string;
  report: ResearchReport;
  createdAt: string;
}

export interface ConversationError {
  id: string;
  query: string;
  title: string;
  message: string;
}

export interface SystemStatus {
  engineConnected: boolean;
  graphStatusLabel: string;
  mode: 'mock' | 'api';
  apiBaseUrl: string;
}
