import {
  EXAMPLE_QUERIES,
  PRESET_REPORTS,
  synthesizeCustomReport,
} from '../data/mockIntelligence';
import {
  EntityType,
  GraphEdge,
  GraphNode,
  QueryKnowledgeGraph,
  ResearchReference,
  ResearchReport,
  SystemStatus,
} from '../types/aurix';

/**
 * AURIX FastAPI + Neo4j Integration Boundary
 * Configure VITE_AURIX_API_URL in the environment to route research synthesis
 * and Neo4j subgraph queries to the Python FastAPI backend.
 */
const DEFAULT_API_BASE =
  (import.meta as unknown as { env?: Record<string, string> }).env
    ?.VITE_AURIX_API_URL ?? '';

export type ApiErrorKind = 'network' | 'validation' | 'llm_unavailable' | 'server';

export class AurixApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly statusCode?: number;

  constructor(kind: ApiErrorKind, message: string, statusCode?: number) {
    super(message);
    this.name = 'AurixApiError';
    this.kind = kind;
    this.statusCode = statusCode;
  }
}

interface ApiGraphNode {
  id: string;
  label: string;
  type: EntityType;
  role_or_sector: string;
  origin: string;
  description: string;
  attributes: Array<{ label: string; value: string }>;
  x: number;
  y: number;
}

interface ApiGraphEdge {
  id: string;
  source: string;
  target: string;
  relationship: string;
  summary: string;
  claims: Array<{
    id: string;
    statement: string;
    evidence: string;
    citation_index: number;
    evidence_id?: string | null;
  }>;
}

interface ApiKnowledgeGraph {
  report_id: string;
  query_focus: string;
  nodes: ApiGraphNode[];
  edges: ApiGraphEdge[];
}

interface ApiReference {
  index: number;
  id: string;
  title: string;
  publisher: string;
  author: string;
  source_type: string;
  published_at: string;
  url: string;
  excerpt: string;
  domain: string;
  evidence_ids: string[];
}

interface ApiEvidenceRecord {
  evidence_id: string;
  text: string;
  section?: string | null;
  page_number?: number | null;
  evidence_type?: string | null;
  score?: number | null;
  rerank_score?: number | null;
  retrieval_methods: string[];
  task_ids: string[];
  gap_ids: string[];
  source_id?: string | null;
  source_title?: string | null;
  source_url?: string | null;
  citation_index?: number | null;
  claims: Array<{
    claim_id: string;
    description: string;
    predicate: string;
    subject: string;
    object: string;
  }>;
}

interface ApiResearchResponse {
  report_id: string;
  query: string;
  status: string;
  generated_at: string;
  final_report: string;
  key_findings: Array<{
    id: string;
    title: string;
    detail: string;
    evidence_ids: string[];
    citation_indices: number[];
    claim_id?: string | null;
    rerank_score?: number | null;
  }>;
  evidences: ApiEvidenceRecord[];
  references: ApiReference[];
  displayed_references?: ApiReference[];
  research_gaps: Array<{
    id: string;
    gap_id: string;
    missing_area: string;
    research_question: string;
    priority: number;
    status: string;
    followup_evidence_count: number;
  }>;
  research_process: {
    stages: Array<{
      id: string;
      label: string;
      status: string;
      detail: string;
    }>;
    tasks: Array<{
      task_id: string;
      question: string;
      priority: number;
      status: string;
      evidence_count: number;
      claim_count: number;
    }>;
    followup_results: Array<{
      gap_id: string;
      research_question: string;
      evidence_count: number;
      claim_count: number;
      evidence_ids: string[];
      status: string;
    }>;
  };
  knowledge_graph: ApiKnowledgeGraph;
  // Stage 4A: auditability fields (optional for backward compatibility).
  citation_validation?: Record<string, unknown>;
  semantic_validation?: Record<string, unknown>;
  deterministic_findings?: Array<Record<string, unknown>>;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

function mapApiGraph(raw: ApiKnowledgeGraph): QueryKnowledgeGraph {
  const nodes: GraphNode[] = (raw.nodes ?? []).map((n) => ({
    id: n.id,
    label: n.label,
    type: n.type,
    roleOrSector: n.role_or_sector,
    origin: n.origin,
    description: n.description,
    attributes: n.attributes ?? [],
    x: n.x,
    y: n.y,
  }));

  const edges: GraphEdge[] = (raw.edges ?? []).map((e) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    relationship: e.relationship,
    summary: e.summary,
    claims: (e.claims ?? []).map((c) => ({
      id: c.id,
      statement: c.statement,
      evidence: c.evidence,
      citationIndex: c.citation_index,
      evidenceId: c.evidence_id ?? undefined,
    })),
  }));

  return {
    reportId: raw.report_id,
    queryFocus: raw.query_focus,
    nodes,
    edges,
  };
}

function mapApiResponseToReport(data: ApiResearchResponse): ResearchReport {
  const references: ResearchReference[] = (data.references ?? []).map((ref) => ({
    index: ref.index,
    id: ref.id,
    title: ref.title,
    publisher: ref.publisher,
    author: ref.author,
    sourceType: ref.source_type,
    publishedAt: ref.published_at,
    url: ref.url,
    excerpt: ref.excerpt,
    domain: ref.domain,
    evidenceIds: ref.evidence_ids ?? [],
  }));

  const displayedReferences: ResearchReference[] = (
    data.displayed_references ?? data.references ?? []
  ).map((ref) => ({
    index: ref.index,
    id: ref.id,
    title: ref.title,
    publisher: ref.publisher,
    author: ref.author,
    sourceType: ref.source_type,
    publishedAt: ref.published_at,
    url: ref.url,
    excerpt: ref.excerpt,
    domain: ref.domain,
    evidenceIds: ref.evidence_ids ?? [],
  }));

  const keyFindings = (data.key_findings ?? []).map((kf) => ({
    id: kf.id,
    title: kf.title,
    detail: kf.detail,
    citationIndices: kf.citation_indices ?? [],
    evidenceIds: kf.evidence_ids ?? [],
    rerankScore: kf.rerank_score ?? null,
  }));

  const researchGaps = (data.research_gaps ?? []).map((gap) => ({
    id: gap.id || gap.gap_id,
    topic: gap.missing_area,
    detail: gap.research_question,
    missingEvidenceType: `Priority ${gap.priority} · ${gap.status === 'investigated' ? 'Follow-up executed' : 'Open inquiry'}`,
    priority: gap.priority,
    status: gap.status,
    followupEvidenceCount: gap.followup_evidence_count,
  }));

  const evidenceRecords = (data.evidences ?? []).map((ev) => ({
    evidenceId: ev.evidence_id,
    text: ev.text,
    section: ev.section ?? null,
    pageNumber: ev.page_number ?? null,
    evidenceType: ev.evidence_type ?? null,
    score: ev.score ?? null,
    rerankScore: ev.rerank_score ?? null,
    retrievalMethods: ev.retrieval_methods ?? [],
    taskIds: ev.task_ids ?? [],
    gapIds: ev.gap_ids ?? [],
    sourceId: ev.source_id ?? null,
    sourceTitle: ev.source_title ?? null,
    sourceUrl: ev.source_url ?? null,
    citationIndex: ev.citation_index ?? null,
    claims: (ev.claims ?? []).map((cl) => ({
      claimId: cl.claim_id,
      description: cl.description,
      predicate: cl.predicate,
      subject: cl.subject,
      object: cl.object,
    })),
  }));

  const processRaw = data.research_process ?? {
    stages: [],
    tasks: [],
    followup_results: [],
  };

  return {
    id: data.report_id || crypto.randomUUID(),
    query: data.query,
    title: data.query,
    subtitle: 'Evidence-backed Graph RAG briefing synthesized from Neo4j intelligence records.',
    generatedAt: data.generated_at || new Date().toISOString(),
    coverageWindow: 'AURIX GRAPH RAG',
    executiveSummary: [{ text: data.final_report }],
    keyFindings,
    sections: [],
    rawReport: data.final_report,
    researchGaps,
    references,
    displayedReferences,
    evidenceRecords,
    researchProcess: {
      stages: processRaw.stages ?? [],
      tasks: (processRaw.tasks ?? []).map((t) => ({
        taskId: t.task_id,
        question: t.question,
        priority: t.priority,
        status: t.status,
        evidenceCount: t.evidence_count,
        claimCount: t.claim_count,
      })),
      followupResults: (processRaw.followup_results ?? []).map((f) => ({
        gapId: f.gap_id,
        researchQuestion: f.research_question,
        evidenceCount: f.evidence_count,
        claimCount: f.claim_count,
        evidenceIds: f.evidence_ids ?? [],
        status: f.status,
      })),
    },
    knowledgeGraph: mapApiGraph(data.knowledge_graph),
    // Stage 4A: carry auditability fields onto the report object.
    citation_validation: data.citation_validation,
    semantic_validation: data.semantic_validation,
    deterministic_findings: data.deterministic_findings,
  };
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as {
      detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
    };
    if (typeof payload.detail === 'string') {
      return payload.detail;
    }
    if (Array.isArray(payload.detail) && payload.detail.length > 0) {
      return payload.detail
        .map((item) => item.msg || 'Validation error')
        .join('; ');
    }
  } catch {
    // Non-JSON response body
  }
  return `HTTP ${response.status}`;
}

export function getInitialSystemStatus(): SystemStatus {
  const hasRemote = Boolean(DEFAULT_API_BASE);
  return {
    engineConnected: !hasRemote,
    graphStatusLabel: hasRemote
      ? 'Connecting to FastAPI + Neo4j…'
      : 'Neo4j Graph Ready (Local Preview)',
    mode: hasRemote ? 'api' : 'mock',
    apiBaseUrl: DEFAULT_API_BASE || 'http://localhost:8000',
  };
}

export async function checkBackendStatus(
  apiBaseUrl: string
): Promise<{ connected: boolean; label: string }> {
  const cleanBase = apiBaseUrl.replace(/\/$/, '');
  try {
    const response = await fetch(`${cleanBase}/status`);
    if (response.ok) {
      return { connected: true, label: 'FastAPI + Neo4j Connected' };
    }
    return {
      connected: false,
      label:
        response.status === 503
          ? 'FastAPI Online · Neo4j Disconnected'
          : `FastAPI Error (${response.status})`,
    };
  } catch {
    return { connected: false, label: 'FastAPI Backend Unreachable' };
  }
}

export async function runResearchInvestigation(
  query: string,
  apiBaseUrl?: string
): Promise<ResearchReport> {
  const trimmed = query.trim();

  if (apiBaseUrl) {
    const cleanBase = apiBaseUrl.replace(/\/$/, '');
    let response: Response;
    try {
      response = await fetch(`${cleanBase}/api/research`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: trimmed }),
      });
    } catch {
      throw new AurixApiError(
        'network',
        `Cannot connect to the AURIX FastAPI backend at ${cleanBase}. Confirm the server is running and CORS allows this origin.`
      );
    }

    if (!response.ok) {
      const detail = await parseErrorDetail(response);
      if (response.status === 422) {
        throw new AurixApiError(
          'validation',
          `Query validation error: ${detail} (queries must be between 3 and 500 characters).`,
          422
        );
      }
      if (response.status === 502 || response.status === 503) {
        throw new AurixApiError('llm_unavailable', detail, response.status);
      }
      throw new AurixApiError(
        'server',
        detail || `Research workflow failed with status ${response.status}.`,
        response.status
      );
    }

    const data = (await response.json()) as ApiResearchResponse;
    return mapApiResponseToReport(data);
  }

  // Local preview mode (used only when no FastAPI backend is configured)
  await sleep(1450);

  const normalized = trimmed.toLowerCase();
  const matchedExample = EXAMPLE_QUERIES.find(
    (eq) =>
      eq.query.toLowerCase() === normalized ||
      normalized.includes(eq.title.toLowerCase())
  );

  if (matchedExample && PRESET_REPORTS[matchedExample.id]) {
    return {
      ...PRESET_REPORTS[matchedExample.id],
      generatedAt: new Date().toISOString(),
    };
  }

  return synthesizeCustomReport(trimmed);
}

export async function fetchQuerySubgraph(
  report: ResearchReport,
  apiBaseUrl?: string
): Promise<QueryKnowledgeGraph> {
  if (report.knowledgeGraph.nodes.length > 0) {
    return report.knowledgeGraph;
  }

  if (apiBaseUrl) {
    const cleanBase = apiBaseUrl.replace(/\/$/, '');
    try {
      const byIdResponse = await fetch(
        `${cleanBase}/api/graph/${encodeURIComponent(report.id)}`
      );
      if (byIdResponse.ok) {
        const raw = (await byIdResponse.json()) as ApiKnowledgeGraph;
        if (raw.nodes && raw.nodes.length > 0) {
          return mapApiGraph(raw);
        }
        // Empty cached graph: fall through to fresh query rather than
        // returning a graph with no nodes.
      }

      const byQueryResponse = await fetch(
        `${cleanBase}/api/graph?query=${encodeURIComponent(report.query)}`
      );
      if (byQueryResponse.ok) {
        const raw = (await byQueryResponse.json()) as ApiKnowledgeGraph;
        return mapApiGraph(raw);
      }
    } catch {
      // Return current graph if endpoint is unreachable
    }
  }

  return report.knowledgeGraph;
}
