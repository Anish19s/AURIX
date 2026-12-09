import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  Cpu,
  Landmark,
  Maximize2,
  Minus,
  Plus,
  User,
  X,
} from 'lucide-react';
import {
  EntityType,
  GraphEdge,
  GraphNode,
  QueryKnowledgeGraph,
  ResearchReference,
} from '../types/aurix';

interface KnowledgeGraphOverlayProps {
  open: boolean;
  graph: QueryKnowledgeGraph;
  references: ResearchReference[];
  onClose: () => void;
  onInspectReference: (reference: ResearchReference) => void;
}

const ENTITY_STYLE: Record<
  EntityType,
  { label: string; stroke: string; fill: string; text: string; short: string }
> = {
  company: {
    label: 'Company',
    stroke: '#D88A55',
    fill: '#202528',
    text: '#E7A77C',
    short: 'CO',
  },
  technology: {
    label: 'Technology',
    stroke: '#E9E7E2',
    fill: '#202528',
    text: '#E9E7E2',
    short: 'TECH',
  },
  person: {
    label: 'Person',
    stroke: '#A9653D',
    fill: '#202528',
    text: '#D88A55',
    short: 'PER',
  },
  institution: {
    label: 'Institution',
    stroke: '#737D80',
    fill: '#202528',
    text: '#A7AFB0',
    short: 'INST',
  },
};

function EntityTypeIcon({ type, className }: { type: EntityType; className?: string }) {
  if (type === 'company') return <Building2 className={className} />;
  if (type === 'technology') return <Cpu className={className} />;
  if (type === 'person') return <User className={className} />;
  return <Landmark className={className} />;
}

export function KnowledgeGraphOverlay({
  open,
  graph,
  references,
  onClose,
  onInspectReference,
}: KnowledgeGraphOverlayProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [hoveredEdgeId, setHoveredEdgeId] = useState<string | null>(null);
  const [typeFilter, setTypeFilter] = useState<'all' | EntityType>('all');
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});
  const [transform, setTransform] = useState({ x: 40, y: 20, scale: 1 });

  const dragState = useRef<{
    mode: 'pan' | 'node' | null;
    nodeId?: string;
    startClientX: number;
    startClientY: number;
    originX: number;
    originY: number;
    moved: boolean;
  }>({
    mode: null,
    startClientX: 0,
    startClientY: 0,
    originX: 0,
    originY: 0,
    moved: false,
  });

  const nodesById = useMemo(() => {
    const map: Record<string, GraphNode> = {};
    for (const n of graph.nodes) map[n.id] = n;
    return map;
  }, [graph.nodes]);

  const edgesById = useMemo(() => {
    const map: Record<string, GraphEdge> = {};
    for (const e of graph.edges) map[e.id] = e;
    return map;
  }, [graph.edges]);

  const referencesByIndex = useMemo(() => {
    const map: Record<number, ResearchReference> = {};
    for (const r of references) map[r.index] = r;
    return map;
  }, [references]);

  useEffect(() => {
    if (!open) return;
    const map: Record<string, { x: number; y: number }> = {};
    for (const n of graph.nodes) {
      map[n.id] = { x: n.x, y: n.y };
    }
    setPositions(map);
    setSelectedNodeId(graph.nodes[0]?.id ?? null);
    setSelectedEdgeId(null);
    setTypeFilter('all');
  }, [graph, open]);

  const fitToView = useCallback(() => {
    const el = containerRef.current;
    if (!el || graph.nodes.length === 0) return;
    const width = el.clientWidth || 880;
    const height = el.clientHeight || 560;

    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const n of graph.nodes) {
      const p = positions[n.id] ?? { x: n.x, y: n.y };
      if (p.x < minX) minX = p.x;
      if (p.x > maxX) maxX = p.x;
      if (p.y < minY) minY = p.y;
      if (p.y > maxY) maxY = p.y;
    }

    const padding = 110;
    const gw = Math.max(220, maxX - minX + padding * 2);
    const gh = Math.max(220, maxY - minY + padding * 2);
    const scale = Math.min(1.25, Math.max(0.5, Math.min(width / gw, height / gh)));

    setTransform({
      scale,
      x: width / 2 - ((minX + maxX) / 2) * scale,
      y: height / 2 - ((minY + maxY) / 2) * scale,
    });
  }, [graph.nodes, positions]);

  useEffect(() => {
    if (!open) return;
    const t = window.setTimeout(() => fitToView(), 40);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, graph.reportId]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose, open]);

  const visibleNodeIds = useMemo(() => {
    const set = new Set<string>();
    for (const n of graph.nodes) {
      if (typeFilter === 'all' || n.type === typeFilter) set.add(n.id);
    }
    return set;
  }, [graph.nodes, typeFilter]);

  const visibleEdges = useMemo(
    () =>
      graph.edges.filter(
        (e) => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target)
      ),
    [graph.edges, visibleNodeIds]
  );

  const activeNodeId = hoveredNodeId ?? selectedNodeId;
  const activeEdge = selectedEdgeId ? edgesById[selectedEdgeId] ?? null : null;
  const activeNode = selectedNodeId ? nodesById[selectedNodeId] ?? null : null;

  const connectedNodes = useMemo(() => {
    if (activeEdge) {
      return new Set([activeEdge.source, activeEdge.target]);
    }
    if (!activeNodeId) return new Set<string>();
    const set = new Set<string>([activeNodeId]);
    for (const edge of visibleEdges) {
      if (edge.source === activeNodeId) set.add(edge.target);
      if (edge.target === activeNodeId) set.add(edge.source);
    }
    return set;
  }, [activeEdge, activeNodeId, visibleEdges]);

  const zoomBy = (factor: number) => {
    const el = containerRef.current;
    const cx = (el?.clientWidth ?? 800) / 2;
    const cy = (el?.clientHeight ?? 520) / 2;
    setTransform((prev) => {
      const nextScale = Math.min(2.4, Math.max(0.4, prev.scale * factor));
      const ratio = nextScale / prev.scale;
      return {
        scale: nextScale,
        x: cx - (cx - prev.x) * ratio,
        y: cy - (cy - prev.y) * ratio,
      };
    });
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    const el = containerRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.09 : 0.91;
    setTransform((prev) => {
      const nextScale = Math.min(2.4, Math.max(0.4, prev.scale * factor));
      const ratio = nextScale / prev.scale;
      return {
        scale: nextScale,
        x: mx - (mx - prev.x) * ratio,
        y: my - (my - prev.y) * ratio,
      };
    });
  };

  const handleCanvasPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    dragState.current = {
      mode: 'pan',
      startClientX: e.clientX,
      startClientY: e.clientY,
      originX: transform.x,
      originY: transform.y,
      moved: false,
    };
  };

  const handleNodePointerDown = (
    e: React.PointerEvent<SVGGElement>,
    nodeId: string
  ) => {
    if (e.button !== 0) return;
    e.stopPropagation();
    const p = positions[nodeId] ?? { x: 0, y: 0 };
    containerRef.current?.setPointerCapture(e.pointerId);
    dragState.current = {
      mode: 'node',
      nodeId,
      startClientX: e.clientX,
      startClientY: e.clientY,
      originX: p.x,
      originY: p.y,
      moved: false,
    };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const ds = dragState.current;
    if (!ds.mode) return;
    const dx = e.clientX - ds.startClientX;
    const dy = e.clientY - ds.startClientY;
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) ds.moved = true;

    if (ds.mode === 'pan') {
      setTransform((prev) => ({
        ...prev,
        x: ds.originX + dx,
        y: ds.originY + dy,
      }));
    } else if (ds.mode === 'node' && ds.nodeId) {
      const id = ds.nodeId;
      setPositions((prev) => ({
        ...prev,
        [id]: {
          x: ds.originX + dx / transform.scale,
          y: ds.originY + dy / transform.scale,
        },
      }));
    }
  };

  const handlePointerUp = () => {
    const ds = dragState.current;
    if (ds.mode === 'node' && ds.nodeId && !ds.moved) {
      setSelectedNodeId(ds.nodeId);
      setSelectedEdgeId(null);
    } else if (ds.mode === 'pan' && !ds.moved) {
      setSelectedNodeId(null);
      setSelectedEdgeId(null);
    }
    dragState.current.mode = null;
  };

  const selectedNodeEdges = useMemo(() => {
    if (!selectedNodeId) return { outgoing: [] as GraphEdge[], incoming: [] as GraphEdge[] };
    return {
      outgoing: graph.edges.filter((e) => e.source === selectedNodeId),
      incoming: graph.edges.filter((e) => e.target === selectedNodeId),
    };
  }, [graph.edges, selectedNodeId]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Knowledge graph explorer"
      className="fixed inset-0 z-50 flex items-center justify-center p-2 sm:p-5"
    >
      <div
        className="fixed inset-0 bg-[#0A0C0D]/80 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="relative z-10 flex h-full w-full max-w-[1440px] flex-col overflow-hidden rounded-lg border border-[#394245] bg-[#141719] shadow-2xl shadow-black/90">
        {/* Overlay Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#394245] bg-[#202528] px-4 py-3 sm:px-6">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-[11px] font-mono text-[#D88A55] uppercase tracking-[0.14em]">
              <span>Knowledge Graph Network</span>
              <span aria-hidden="true" className="text-[#737D80]">·</span>
              <span className="text-[#A7AFB0] tabular-nums">
                {graph.nodes.length} Entities · {graph.edges.length} Connections
              </span>
            </div>
            <h2 className="mt-0.5 font-display text-[15px] font-semibold text-[#E9E7E2] truncate">
              {graph.queryFocus}
            </h2>
          </div>

          <div className="flex items-center gap-2.5 ml-auto">
            {/* Entity Type Filter */}
            <div
              role="group"
              aria-label="Filter graph entity types"
              className="hidden md:flex items-center gap-1 rounded-md border border-[#394245] bg-[#141719] p-1"
            >
              {(
                [
                  { id: 'all', label: 'All' },
                  { id: 'company', label: 'Companies' },
                  { id: 'technology', label: 'Technologies' },
                  { id: 'person', label: 'People' },
                  { id: 'institution', label: 'Institutions' },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setTypeFilter(tab.id)}
                  className={`rounded px-2.5 py-1 text-[12px] font-medium transition-colors whitespace-nowrap ${
                    typeFilter === tab.id
                      ? 'bg-[#30383B] text-[#E7A77C] border border-[#D88A55]/50'
                      : 'text-[#A7AFB0] hover:text-[#E9E7E2] border border-transparent'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={onClose}
              aria-label="Close knowledge graph"
              className="inline-flex items-center gap-1.5 rounded-md border border-[#394245] bg-[#30383B] px-3 py-1.5 text-[12.5px] font-medium text-[#E9E7E2] hover:border-[#737D80] transition-colors"
            >
              <X className="h-4 w-4" />
              <span className="hidden sm:inline">Close</span>
            </button>
          </div>
        </div>

        {/* Main Split Workspace: Interactive Canvas + Inspector */}
        <div className="flex flex-1 min-h-0 flex-col lg:flex-row overflow-hidden">
          {/* Interactive Graph Canvas */}
          <div className="relative flex-1 min-h-[340px] overflow-hidden bg-[#141719]">
            <div
              ref={containerRef}
              onWheel={handleWheel}
              onPointerDown={handleCanvasPointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
              className="h-full w-full cursor-grab active:cursor-grabbing select-none touch-none"
            >
              <svg className="h-full w-full block">
                <defs>
                  <pattern
                    id="aurix-obsidian-grid"
                    width="32"
                    height="32"
                    patternUnits="userSpaceOnUse"
                  >
                    <path
                      d="M 32 0 L 0 0 0 32"
                      fill="none"
                      stroke="rgba(57, 66, 69, 0.28)"
                      strokeWidth="0.7"
                    />
                  </pattern>
                  <marker
                    id="edge-arrow-muted"
                    viewBox="0 0 10 10"
                    refX="20"
                    refY="5"
                    markerWidth="5"
                    markerHeight="5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#737D80" />
                  </marker>
                  <marker
                    id="edge-arrow-copper"
                    viewBox="0 0 10 10"
                    refX="20"
                    refY="5"
                    markerWidth="5.5"
                    markerHeight="5.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#D88A55" />
                  </marker>
                </defs>

                <rect width="100%" height="100%" fill="url(#aurix-obsidian-grid)" />

                <g
                  transform={`translate(${transform.x}, ${transform.y}) scale(${transform.scale})`}
                >
                  {/* Fine Connecting Lines */}
                  {visibleEdges.map((edge) => {
                    const s = positions[edge.source];
                    const t = positions[edge.target];
                    if (!s || !t) return null;

                    const isSelectedEdge = selectedEdgeId === edge.id;
                    const isHoveredEdge = hoveredEdgeId === edge.id;
                    const isConnectedToFocus =
                      activeNodeId &&
                      (edge.source === activeNodeId || edge.target === activeNodeId);

                    const highlighted =
                      isSelectedEdge || isHoveredEdge || Boolean(isConnectedToFocus);
                    const dimmed =
                      (Boolean(activeNodeId) || Boolean(selectedEdgeId)) && !highlighted;

                    const midX = (s.x + t.x) / 2;
                    const midY = (s.y + t.y) / 2;

                    return (
                      <g
                        key={edge.id}
                        style={{
                          opacity: dimmed ? 0.18 : 1,
                          transition: 'opacity 150ms ease-out',
                        }}
                      >
                        <line
                          x1={s.x}
                          y1={s.y}
                          x2={t.x}
                          y2={t.y}
                          stroke="transparent"
                          strokeWidth={14}
                          className="cursor-pointer"
                          onPointerDown={(e) => e.stopPropagation()}
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedEdgeId(edge.id);
                            setSelectedNodeId(null);
                          }}
                          onPointerEnter={() => setHoveredEdgeId(edge.id)}
                          onPointerLeave={() =>
                            setHoveredEdgeId((prev) => (prev === edge.id ? null : prev))
                          }
                        />

                        <line
                          x1={s.x}
                          y1={s.y}
                          x2={t.x}
                          y2={t.y}
                          stroke={
                            isSelectedEdge
                              ? '#E7A77C'
                              : highlighted
                              ? '#D88A55'
                              : '#394245'
                          }
                          strokeWidth={isSelectedEdge ? 2.2 : highlighted ? 1.6 : 1.1}
                          markerEnd={
                            highlighted ? 'url(#edge-arrow-copper)' : 'url(#edge-arrow-muted)'
                          }
                          className="pointer-events-none"
                        />

                        <g
                          transform={`translate(${midX}, ${midY})`}
                          className="cursor-pointer"
                          onPointerDown={(e) => e.stopPropagation()}
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedEdgeId(edge.id);
                            setSelectedNodeId(null);
                          }}
                        >
                          {(() => {
                            const pillWidth = Math.max(96, edge.relationship.length * 6.2 + 18);
                            return (
                              <rect
                                x={-pillWidth / 2}
                                y={-9}
                                width={pillWidth}
                                height={18}
                                rx={3}
                                fill={isSelectedEdge ? '#30383B' : '#141719'}
                                stroke={highlighted ? '#D88A55' : '#394245'}
                                strokeWidth={0.8}
                              />
                            );
                          })()}
                          <text
                            textAnchor="middle"
                            dominantBaseline="central"
                            fill={highlighted ? '#E7A77C' : '#737D80'}
                            fontSize="8.5"
                            fontFamily="IBM Plex Mono, monospace"
                            fontWeight="500"
                          >
                            {edge.relationship}
                          </text>
                        </g>
                      </g>
                    );
                  })}

                  {/* Geometric Nodes */}
                  {graph.nodes
                    .filter((n) => visibleNodeIds.has(n.id))
                    .map((node) => {
                      const pos = positions[node.id] ?? { x: node.x, y: node.y };
                      const st = ENTITY_STYLE[node.type] ?? ENTITY_STYLE.institution;
                      const isSelected = selectedNodeId === node.id;
                      const isHovered = hoveredNodeId === node.id;
                      const hasFocus = Boolean(activeNodeId) || Boolean(selectedEdgeId);
                      const isConnected = connectedNodes.has(node.id);
                      const dimmed = hasFocus && !isConnected;

                      return (
                        <g
                          key={node.id}
                          transform={`translate(${pos.x}, ${pos.y})`}
                          onPointerDown={(e) => handleNodePointerDown(e, node.id)}
                          onPointerEnter={() => setHoveredNodeId(node.id)}
                          onPointerLeave={() =>
                            setHoveredNodeId((prev) => (prev === node.id ? null : prev))
                          }
                          className="cursor-pointer"
                          style={{
                            opacity: dimmed ? 0.24 : 1,
                            transition: 'opacity 150ms ease-out',
                          }}
                        >
                          {node.type === 'company' && (
                            <>
                              {(isSelected || isHovered) && (
                                <circle
                                  r={27}
                                  fill="none"
                                  stroke={isSelected ? '#E7A77C' : '#737D80'}
                                  strokeWidth={1.4}
                                />
                              )}
                              <circle
                                r={21}
                                fill={isSelected ? '#30383B' : st.fill}
                                stroke={isSelected ? '#E7A77C' : st.stroke}
                                strokeWidth={isSelected ? 2 : 1.5}
                              />
                            </>
                          )}

                          {node.type === 'technology' && (
                            <>
                              {(isSelected || isHovered) && (
                                <rect
                                  x={-21}
                                  y={-21}
                                  width={42}
                                  height={42}
                                  rx={4}
                                  transform="rotate(45)"
                                  fill="none"
                                  stroke={isSelected ? '#E7A77C' : '#737D80'}
                                  strokeWidth={1.4}
                                />
                              )}
                              <rect
                                x={-16}
                                y={-16}
                                width={32}
                                height={32}
                                rx={3}
                                transform="rotate(45)"
                                fill={isSelected ? '#30383B' : st.fill}
                                stroke={isSelected ? '#E7A77C' : st.stroke}
                                strokeWidth={isSelected ? 2 : 1.4}
                              />
                            </>
                          )}

                          {node.type === 'person' && (
                            <>
                              {(isSelected || isHovered) && (
                                <circle
                                  r={22}
                                  fill="none"
                                  stroke={isSelected ? '#E7A77C' : '#737D80'}
                                  strokeWidth={1.4}
                                />
                              )}
                              <circle
                                r={16}
                                fill={isSelected ? '#30383B' : st.fill}
                                stroke={isSelected ? '#E7A77C' : st.stroke}
                                strokeWidth={isSelected ? 2 : 1.4}
                              />
                            </>
                          )}

                          {node.type === 'institution' && (
                            <>
                              {(isSelected || isHovered) && (
                                <rect
                                  x={-24}
                                  y={-19}
                                  width={48}
                                  height={38}
                                  rx={6}
                                  fill="none"
                                  stroke={isSelected ? '#E7A77C' : '#737D80'}
                                  strokeWidth={1.4}
                                />
                              )}
                              <rect
                                x={-19}
                                y={-14}
                                width={38}
                                height={28}
                                rx={4}
                                fill={isSelected ? '#30383B' : st.fill}
                                stroke={isSelected ? '#E7A77C' : st.stroke}
                                strokeWidth={isSelected ? 2 : 1.4}
                              />
                            </>
                          )}

                          <text
                            textAnchor="middle"
                            dominantBaseline="central"
                            fill={isSelected ? '#E7A77C' : st.text}
                            fontSize="9"
                            fontFamily="IBM Plex Mono, monospace"
                            fontWeight="600"
                          >
                            {st.short}
                          </text>

                          <text
                            y={32}
                            textAnchor="middle"
                            fill={isSelected ? '#E9E7E2' : '#A7AFB0'}
                            fontSize="11.5"
                            fontWeight={isSelected ? '600' : '500'}
                            fontFamily="Inter, sans-serif"
                            style={{
                              paintOrder: 'stroke',
                              stroke: '#141719',
                              strokeWidth: '4px',
                              strokeLinejoin: 'round',
                            }}
                          >
                            {node.label}
                          </text>
                        </g>
                      );
                    })}
                </g>
              </svg>
              {graph.nodes.length === 0 && (
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-6">
                  <div className="max-w-md rounded-lg border border-[#394245] bg-[#202528]/95 p-5 text-center">
                    <div className="font-mono text-[11px] uppercase tracking-wider text-[#D88A55]">
                      No Matching Entities
                    </div>
                    <p className="mt-2 text-[13px] leading-relaxed text-[#A7AFB0]">
                      No Neo4j entity nodes matched the entities and evidence retrieved for this investigation.
                    </p>
                  </div>
                </div>
              )}
            </div>

            {/* Zoom & Fit Controls */}
            <div className="absolute top-3 right-3 flex items-center rounded-md border border-[#394245] bg-[#202528]/95">
              <button
                type="button"
                onClick={() => zoomBy(0.85)}
                aria-label="Zoom out"
                className="p-2 text-[#A7AFB0] hover:text-[#E9E7E2] transition-colors"
              >
                <Minus className="h-3.5 w-3.5" />
              </button>
              <span className="px-2 font-mono text-[11.5px] text-[#A7AFB0] tabular-nums border-x border-[#394245]">
                {Math.round(transform.scale * 100)}%
              </span>
              <button
                type="button"
                onClick={() => zoomBy(1.18)}
                aria-label="Zoom in"
                className="p-2 text-[#A7AFB0] hover:text-[#E9E7E2] transition-colors"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={fitToView}
                aria-label="Fit graph to screen"
                title="Fit to screen"
                className="border-l border-[#394245] p-2 text-[#A7AFB0] hover:text-[#E9E7E2] transition-colors"
              >
                <Maximize2 className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* Bottom Legend */}
            <div className="pointer-events-none absolute bottom-3 left-3 flex flex-wrap items-center gap-4 rounded-md border border-[#394245] bg-[#202528]/95 px-3.5 py-2 text-[11.5px] text-[#A7AFB0]">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full border border-[#D88A55] bg-[#202528]" />
                Company
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rotate-45 border border-[#E9E7E2] bg-[#202528]" />
                Technology
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full border border-[#A9653D] bg-[#202528]" />
                Person
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-3 rounded-[2px] border border-[#737D80] bg-[#202528]" />
                Institution
              </span>
              <span className="hidden sm:inline text-[#737D80] border-l border-[#394245] pl-3">
                Click any node or relationship label to inspect evidence
              </span>
            </div>
          </div>

          {/* Right Details Panel */}
          <aside
            aria-label="Entity and relationship details"
            className="w-full lg:w-[390px] shrink-0 border-t lg:border-t-0 lg:border-l border-[#394245] bg-[#202528] overflow-y-auto"
          >
            {activeEdge ? (
              <div className="p-5 sm:p-6 space-y-5">
                <div>
                  <div className="font-mono text-[11px] text-[#D88A55] uppercase tracking-[0.14em]">
                    Relationship Evidence
                  </div>
                  <div className="mt-2.5 rounded-md border border-[#394245] bg-[#141719] p-3.5">
                    <div className="font-display text-[13.5px] font-medium text-[#E9E7E2]">
                      {nodesById[activeEdge.source]?.label ?? activeEdge.source}
                    </div>
                    <div className="my-1.5 flex items-center gap-1.5 font-mono text-[11px] text-[#E7A77C]">
                      <ArrowRight className="h-3 w-3" />
                      <span>{activeEdge.relationship}</span>
                    </div>
                    <div className="font-display text-[13.5px] font-medium text-[#E9E7E2]">
                      {nodesById[activeEdge.target]?.label ?? activeEdge.target}
                    </div>
                  </div>
                  <p className="mt-3 text-[13px] leading-relaxed text-[#A7AFB0]">
                    {activeEdge.summary}
                  </p>
                </div>

                <div className="border-t border-[#394245] pt-4 space-y-3">
                  <h3 className="font-mono text-[11px] uppercase tracking-wider text-[#737D80]">
                    Verified Claims ({activeEdge.claims.length})
                  </h3>
                  {activeEdge.claims.length === 0 && (
                    <div className="rounded-md border border-[#394245] bg-[#141719] p-3.5 text-[12.5px] leading-relaxed text-[#A7AFB0]">
                      Direct structural relationship stored in Neo4j between these entities.
                    </div>
                  )}
                  {activeEdge.claims.map((claim, idx) => {
                    const ref = referencesByIndex[claim.citationIndex];
                    return (
                      <div
                        key={claim.id}
                        className="rounded-md border border-[#394245] bg-[#141719] p-3.5 space-y-2"
                      >
                        <div className="flex items-baseline gap-2">
                          <span className="font-mono text-[11px] text-[#D88A55] shrink-0">
                            EV-{String(idx + 1).padStart(2, '0')}
                          </span>
                          <p className="text-[13px] font-medium text-[#E9E7E2]">
                            {claim.statement}
                          </p>
                        </div>
                        <p className="text-[12.5px] leading-relaxed text-[#A7AFB0]">
                          {claim.evidence}
                        </p>
                        {ref && (
                          <button
                            type="button"
                            onClick={() => onInspectReference(ref)}
                            className="inline-flex items-center gap-1.5 font-mono text-[11px] text-[#E7A77C] hover:underline"
                          >
                            <span>[{ref.index}]</span>
                            <span className="truncate max-w-[260px]">
                              {ref.title}
                            </span>
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>

                <div className="border-t border-[#394245] pt-4 flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedNodeId(activeEdge.source);
                      setSelectedEdgeId(null);
                    }}
                    className="flex-1 rounded-md border border-[#394245] bg-[#30383B] px-3 py-2 text-[12px] font-medium text-[#E9E7E2] hover:border-[#D88A55] truncate"
                  >
                    Inspect {nodesById[activeEdge.source]?.label}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedNodeId(activeEdge.target);
                      setSelectedEdgeId(null);
                    }}
                    className="flex-1 rounded-md border border-[#394245] bg-[#30383B] px-3 py-2 text-[12px] font-medium text-[#E9E7E2] hover:border-[#D88A55] truncate"
                  >
                    Inspect {nodesById[activeEdge.target]?.label}
                  </button>
                </div>
              </div>
            ) : activeNode ? (
              <div className="p-5 sm:p-6 space-y-5">
                <div>
                  <div className="flex items-center gap-2 text-[12px] text-[#A7AFB0]">
                    <EntityTypeIcon
                      type={activeNode.type}
                      className="h-3.5 w-3.5 text-[#D88A55]"
                    />
                    <span>{ENTITY_STYLE[activeNode.type].label}</span>
                    <span aria-hidden="true" className="text-[#737D80]">·</span>
                    <span>{activeNode.roleOrSector}</span>
                  </div>
                  <h3 className="mt-1.5 font-display text-[18px] font-semibold text-[#E9E7E2]">
                    {activeNode.label}
                  </h3>
                  <p className="mt-2 text-[13.5px] leading-relaxed text-[#A7AFB0]">
                    {activeNode.description}
                  </p>
                </div>

                <dl className="grid grid-cols-2 gap-2.5 border-t border-[#394245] pt-4">
                  <div className="rounded-md border border-[#394245] bg-[#141719] px-3 py-2">
                    <dt className="text-[11px] text-[#737D80]">Origin / Scope</dt>
                    <dd className="mt-0.5 text-[12.5px] font-medium text-[#E9E7E2] truncate">
                      {activeNode.origin}
                    </dd>
                  </div>
                  {activeNode.attributes.map((attr) => (
                    <div
                      key={attr.label}
                      className="rounded-md border border-[#394245] bg-[#141719] px-3 py-2"
                    >
                      <dt className="text-[11px] text-[#737D80] truncate">
                        {attr.label}
                      </dt>
                      <dd className="mt-0.5 font-mono text-[12.5px] font-medium text-[#E9E7E2] tabular-nums truncate">
                        {attr.value}
                      </dd>
                    </div>
                  ))}
                </dl>

                <div className="border-t border-[#394245] pt-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <h4 className="font-mono text-[11px] uppercase tracking-wider text-[#737D80]">
                      Relationships (
                      {selectedNodeEdges.outgoing.length +
                        selectedNodeEdges.incoming.length}
                      )
                    </h4>
                    <span className="text-[11px] text-[#737D80]">
                      Click to inspect claims
                    </span>
                  </div>

                  <div className="space-y-2">
                    {selectedNodeEdges.outgoing.map((edge) => {
                      const targetNode = nodesById[edge.target];
                      if (!targetNode) return null;
                      return (
                        <button
                          key={edge.id}
                          type="button"
                          onClick={() => {
                            setSelectedEdgeId(edge.id);
                            setSelectedNodeId(null);
                          }}
                          className="w-full rounded-md border border-[#394245] bg-[#141719] p-3 text-left hover:border-[#D88A55] hover:bg-[#30383B]/40 transition-colors"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#D88A55]">
                              <ArrowRight className="h-3 w-3" />
                              {edge.relationship}
                            </span>
                            <span className="font-mono text-[10.5px] text-[#737D80]">
                              {edge.claims.length} claim
                              {edge.claims.length === 1 ? '' : 's'}
                            </span>
                          </div>
                          <div className="mt-1 font-display text-[13px] font-medium text-[#E9E7E2]">
                            {targetNode.label}
                          </div>
                          <p className="mt-0.5 text-[12px] text-[#A7AFB0] line-clamp-2">
                            {edge.summary}
                          </p>
                        </button>
                      );
                    })}

                    {selectedNodeEdges.incoming.map((edge) => {
                      const sourceNode = nodesById[edge.source];
                      if (!sourceNode) return null;
                      return (
                        <button
                          key={edge.id}
                          type="button"
                          onClick={() => {
                            setSelectedEdgeId(edge.id);
                            setSelectedNodeId(null);
                          }}
                          className="w-full rounded-md border border-[#394245] bg-[#141719] p-3 text-left hover:border-[#D88A55] hover:bg-[#30383B]/40 transition-colors"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#E7A77C]">
                              <ArrowLeft className="h-3 w-3" />
                              {edge.relationship}
                            </span>
                            <span className="font-mono text-[10.5px] text-[#737D80]">
                              {edge.claims.length} claim
                              {edge.claims.length === 1 ? '' : 's'}
                            </span>
                          </div>
                          <div className="mt-1 font-display text-[13px] font-medium text-[#E9E7E2]">
                            {sourceNode.label}
                          </div>
                          <p className="mt-0.5 text-[12px] text-[#A7AFB0] line-clamp-2">
                            {edge.summary}
                          </p>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-6 space-y-4">
                <h3 className="font-display text-[14px] font-semibold text-[#E9E7E2]">
                  Network Inspector
                </h3>
                <p className="text-[13px] leading-relaxed text-[#A7AFB0]">
                  Select any entity node to examine its attributes and connections, or click directly on a relationship edge label to inspect supporting claims and source citations.
                </p>

                <div className="border-t border-[#394245] pt-4 space-y-1.5">
                  <div className="font-mono text-[11px] uppercase tracking-wider text-[#737D80] mb-2">
                    Entities in Investigation
                  </div>
                  {graph.nodes
                    .filter((n) => visibleNodeIds.has(n.id))
                    .map((n) => (
                      <button
                        key={n.id}
                        type="button"
                        onClick={() => {
                          setSelectedNodeId(n.id);
                          setSelectedEdgeId(null);
                        }}
                        className="flex w-full items-center justify-between gap-2 rounded-md border border-[#394245] bg-[#141719] px-3 py-2 text-left hover:border-[#D88A55] transition-colors"
                      >
                        <span className="text-[13px] font-medium text-[#E9E7E2] truncate">
                          {n.label}
                        </span>
                        <span className="font-mono text-[11px] text-[#737D80] uppercase shrink-0">
                          {n.type}
                        </span>
                      </button>
                    ))}
                </div>
              </div>
            )}
          </aside>
        </div>
      </div>
    </div>
  );
}
