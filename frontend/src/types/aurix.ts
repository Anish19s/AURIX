export type EntityType = 'company' | 'technology' | 'person' | 'institution';

export interface RelationshipClaim {
  id: string;
  statement: string;
  evidence: string;
  citationIndex: number;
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
  sourceType:
    | 'SEC Filing'
    | 'Technical Paper'
    | 'Earnings Transcript'
    | 'Industry Brief'
    | 'Patent Filing'
    | 'Regulatory Dossier';
  publishedAt: string;
  url: string;
  excerpt: string;
  domain: string;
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
  }>;
  sections: ResearchSection[];
  researchGaps: ResearchGap[];
  references: ResearchReference[];
  knowledgeGraph: QueryKnowledgeGraph;
  rawReport?: string;
}

export interface ExampleQuery {
  id: string;
  title: string;
  query: string;
  category: string;
}

export interface ResearchHistoryItem {
  id: string;
  query: string;
  title: string;
  generatedAt: string;
  citationCount: number;
  entityCount: number;
}

export interface SystemStatus {
  engineConnected: boolean;
  graphStatusLabel: string;
  mode: 'mock' | 'api';
  apiBaseUrl: string;
}
