import {
  ExampleQuery,
  GraphEdge,
  GraphNode,
  ResearchReference,
  ResearchReport,
} from '../types/aurix';

export const EXAMPLE_QUERIES: ExampleQuery[] = [
  {
    id: 'eq-silicon',
    title: 'Custom AI Silicon & Packaging Bottlenecks',
    query:
      'Analyze custom AI silicon roadmaps across hyperscalers and merchant GPU challengers for 2026–2028, focusing on HBM4 and CoWoS-L packaging supply.',
    category: 'Semiconductors & Supply Chain',
  },
  {
    id: 'eq-inference',
    title: 'Test-Time Compute & Inference Economics',
    query:
      'How are adaptive test-time compute scaling and sparse MoE architectures reshaping frontier AI inference costs and hardware bottlenecks?',
    category: 'Model Architecture & Compute',
  },
  {
    id: 'eq-power',
    title: 'Hyperscale Power & Grid Interconnection',
    query:
      'Assess North American power grid bottlenecks, nuclear PPAs, and transformer lead times constraining gigawatt-scale AI cluster energization.',
    category: 'Energy & Infrastructure',
  },
  {
    id: 'eq-agents',
    title: 'Regulated Enterprise Agent Governance',
    query:
      'Evaluate constitutional verification, tool-boundary guardrails, and EU AI Office compliance requirements for autonomous enterprise agents.',
    category: 'Safety & Regulatory Policy',
  },
];

const SHARED_REFERENCES: Record<string, ResearchReference> = {
  tsmcQ3: {
    index: 1,
    id: 'ref-tsmc-q3',
    title: 'TSMC Q3 2026 Earnings Call Transcript & CoWoS-L Allocation Commentary',
    publisher: 'Taiwan Semiconductor Manufacturing Co.',
    author: 'C.C. Wei, Wendell Huang',
    sourceType: 'Earnings Transcript',
    publishedAt: '2026-10-17',
    url: 'https://investor.tsmc.com/english/quarterly-results/2026/q3',
    excerpt:
      'Advanced packaging revenue now exceeds 11.4% of total wafer and assembly turnover, led by CoWoS-L interposer lines dedicated to multi-reticle AI accelerators. N2 reservations show hyperscale custom ASICs at 34% of initial tape-outs.',
    domain: 'Semiconductor Packaging',
  },
  nvda10q: {
    index: 2,
    id: 'ref-nvda-10q',
    title: 'NVIDIA Corporation Form 10-Q — Blackwell Ultra Ramp & NVLink Attachment',
    publisher: 'U.S. Securities and Exchange Commission',
    author: 'NVIDIA Investor Relations',
    sourceType: 'SEC Filing',
    publishedAt: '2026-09-04',
    url: 'https://www.sec.gov/edgar/browse/?CIK=0001045810',
    excerpt:
      'Non-cancelable inventory purchase obligations expanded to $38.4 billion, reflecting long-lead HBM4 stacked DRAM and CoWoS-L substrate commitments. Rack-scale NVL72 and NVL144 systems accounted for 62% of hyperscaler shipments.',
    domain: 'AI Compute Hardware',
  },
  hbm4Patent: {
    index: 3,
    id: 'ref-hbm4-patent',
    title: 'Hybrid-Bonded 16-Hi HBM4 Logic Base Die & Thermal TSV Architecture',
    publisher: 'USPTO / Semiconductor Packaging Consortium',
    author: 'Memory Interconnect Working Group',
    sourceType: 'Patent Filing',
    publishedAt: '2026-05-19',
    url: 'https://patents.uspto.gov/',
    excerpt:
      'Transitioning the HBM4 base die to 5nm foundry logic processes enables 2048-bit interfaces, near-memory collective reduction primitives, and copper-to-copper hybrid bonding for 1,400W+ TDP accelerator packages.',
    domain: 'Memory Architecture',
  },
  amdMi350: {
    index: 4,
    id: 'ref-amd-mi350',
    title: 'AMD Instinct MI350X CDNA 4 Architecture & ROCm 7.2 Whitepaper',
    publisher: 'Advanced Micro Devices',
    author: 'AMD Data Center Architecture Team',
    sourceType: 'Technical Paper',
    publishedAt: '2026-07-14',
    url: 'https://www.amd.com/en/products/accelerators/instinct.html',
    excerpt:
      'Native FP4 hardware execution delivers a 2.4x inference throughput gain per rack unit on 405B-parameter Mixture-of-Experts models relative to prior clusters, paired with open UALink multi-node fabric support.',
    domain: 'AI Compute Hardware',
  },
  awsTrainium: {
    index: 5,
    id: 'ref-aws-trainium',
    title: 'AWS Custom Silicon & Trainium3 UltraServer Optical Switching Brief',
    publisher: 'Amazon Web Services',
    author: 'AWS Annapurna Labs',
    sourceType: 'Industry Brief',
    publishedAt: '2026-09-12',
    url: 'https://aws.amazon.com/machine-learning/trainium/',
    excerpt:
      'Custom 2nm/3nm ASIC co-design paired with direct optical circuit switching across 100k+ chip pods trims inference cost per million reasoning tokens by 36% relative to merchant accelerators in internal workloads.',
    domain: 'Hyperscale Silicon',
  },
  deepmindTtc: {
    index: 6,
    id: 'ref-deepmind-ttc',
    title: 'Scaling Laws for Adaptive Test-Time Search in Scientific Discovery',
    publisher: 'Google DeepMind',
    author: 'Demis Hassabis et al.',
    sourceType: 'Technical Paper',
    publishedAt: '2026-09-29',
    url: 'https://deepmind.google/research/',
    excerpt:
      'A 70B sparse MoE policy coupled with dynamic verifier-guided tree search matches a 1.2T dense baseline at 44% lower total FLOP expenditure on formal theorem and materials synthesis benchmarks.',
    domain: 'Model Architecture',
  },
  cerebrasWse: {
    index: 7,
    id: 'ref-cerebras-wse',
    title: 'Wafer-Scale SRAM Inference Fabric for Low-Latency Reasoning Chains',
    publisher: 'Cerebras Systems',
    author: 'Andrew Feldman, Sean Lie',
    sourceType: 'Industry Brief',
    publishedAt: '2026-06-11',
    url: 'https://www.cerebras.ai/blog',
    excerpt:
      'Eliminating off-package HBM hops sustains over 2,400 tokens/sec per stream on 70B-class reasoning workloads as chain lengths extend from 500 to 16,000 tokens.',
    domain: 'Specialized Silicon',
  },
  openaiEval: {
    index: 8,
    id: 'ref-openai-eval',
    title: 'OpenAI Enterprise Reasoning Telemetry & KV-Cache Scheduling Study',
    publisher: 'OpenAI Applied Research',
    author: 'OpenAI Systems Team',
    sourceType: 'Industry Brief',
    publishedAt: '2026-10-28',
    url: 'https://openai.com/research/',
    excerpt:
      'Enterprise deployments route 78% of routine extraction tasks to distilled sparse models while reserving deep test-time reasoning budgets for exception adjudication, requiring tight NVLink 5 KV-cache tiering.',
    domain: 'Enterprise AI Systems',
  },
  msft10k: {
    index: 9,
    id: 'ref-msft-10k',
    title: 'Microsoft FY26 Form 10-K — Cloud CapEx & Clean Baseload Procurement',
    publisher: 'U.S. Securities and Exchange Commission',
    author: 'Microsoft Corporation',
    sourceType: 'SEC Filing',
    publishedAt: '2026-07-30',
    url: 'https://www.sec.gov/edgar/browse/?CIK=0000789019',
    excerpt:
      'Annual capital expenditures rose 38% YoY to $88B+, supporting liquid-cooled multi-vendor GPU/ASIC clusters backed by 15-year nuclear and geothermal PPAs across PJM and ERCOT.',
    domain: 'Hyperscale Infrastructure',
  },
  fercGrid: {
    index: 10,
    id: 'ref-ferc-grid',
    title: 'North American Bulk Power Grid Interconnection & Hyperscale Load Study',
    publisher: 'NERC / Federal Energy Regulatory Commission',
    author: 'Grid Reliability Task Force',
    sourceType: 'Regulatory Dossier',
    publishedAt: '2026-08-08',
    url: 'https://www.ferc.gov/',
    excerpt:
      '42 GW of hyperscale data center load sits in interconnection queues; large-step substation transformer lead times remain 110–145 weeks, shifting deployments to behind-the-meter generation.',
    domain: 'Energy & Grid Infrastructure',
  },
  anthropicSafety: {
    index: 11,
    id: 'ref-anthropic-safety',
    title: 'Scalable Oversight & Constitutional Verification for Tool-Using Agents',
    publisher: 'Anthropic Research',
    author: 'Anthropic Alignment Group',
    sourceType: 'Technical Paper',
    publishedAt: '2026-08-22',
    url: 'https://www.anthropic.com/research',
    excerpt:
      'Integrating lightweight verifier passes at intermediate tool-call boundaries reduced unauthorized state mutations by 87% compared with post-hoc output filtering across financial sandboxes.',
    domain: 'AI Safety & Alignment',
  },
  euAiAct: {
    index: 12,
    id: 'ref-eu-ai-act',
    title: 'European AI Office Implementing Rules on Systemic & Annex III Workflows',
    publisher: 'European Commission AI Office',
    author: 'Directorate-General CNECT',
    sourceType: 'Regulatory Dossier',
    publishedAt: '2026-10-03',
    url: 'https://digital-strategy.ec.europa.eu/en/policies/ai-office',
    excerpt:
      'Providers deploying autonomous workflow agents in Annex III high-risk domains must retain immutable tool-invocation trace logs, deterministic override hooks, and post-training RL compute disclosures.',
    domain: 'AI Governance & Policy',
  },
};

function reindexReferences(refs: ResearchReference[]): {
  references: ResearchReference[];
  indexMap: Record<string, number>;
} {
  const indexMap: Record<string, number> = {};
  const reindexed = refs.map((ref, idx) => {
    const newIndex = idx + 1;
    indexMap[ref.id] = newIndex;
    return { ...ref, index: newIndex };
  });
  return { references: reindexed, indexMap };
}

export const PRESET_REPORTS: Record<string, ResearchReport> = {
  'eq-silicon': (() => {
    const { references } = reindexReferences([
      SHARED_REFERENCES.tsmcQ3,
      SHARED_REFERENCES.nvda10q,
      SHARED_REFERENCES.hbm4Patent,
      SHARED_REFERENCES.amdMi350,
      SHARED_REFERENCES.awsTrainium,
      SHARED_REFERENCES.msft10k,
    ]);

    const nodes: GraphNode[] = [
      {
        id: 'n-tsmc',
        label: 'TSMC',
        type: 'company',
        roleOrSector: 'Foundry & Advanced Packaging',
        origin: 'Hsinchu, Taiwan',
        description:
          'Sole high-volume foundry executing N3/N2 logic wafers and CoWoS-L 2.5D packaging for leading merchant and hyperscale AI silicon.',
        attributes: [
          { label: 'Adv. Packaging Share', value: '11.4% rev' },
          { label: 'N2 Custom ASIC Share', value: '34% tape-outs' },
        ],
        x: 460,
        y: 250,
      },
      {
        id: 'n-nvidia',
        label: 'NVIDIA',
        type: 'company',
        roleOrSector: 'Accelerated Computing',
        origin: 'Santa Clara, CA',
        description:
          'Dominant supplier of rack-scale training and inference clusters anchored by NVLink 5 coherent fabrics.',
        attributes: [
          { label: 'Inventory Commitments', value: '$38.4B' },
          { label: 'Rack Shipment Mix', value: '62% NVL' },
        ],
        x: 240,
        y: 160,
      },
      {
        id: 'n-amd',
        label: 'AMD',
        type: 'company',
        roleOrSector: 'Chiplet GPU Challenger',
        origin: 'Santa Clara, CA',
        description:
          'Scaling Instinct MI350X inference clusters across hyperscalers via native FP4 units and open UALink fabrics.',
        attributes: [
          { label: 'FP4 Inference Gain', value: '2.4x' },
          { label: 'Software Stack', value: 'ROCm 7.2' },
        ],
        x: 240,
        y: 350,
      },
      {
        id: 'n-aws',
        label: 'AWS Annapurna',
        type: 'company',
        roleOrSector: 'Hyperscale Custom ASIC',
        origin: 'Seattle, WA',
        description:
          'Amazon custom silicon division building Trainium3 UltraServers with direct optical circuit switching.',
        attributes: [
          { label: 'Inference Cost Delta', value: '-36%' },
          { label: 'Pod Scale', value: '100k+ chips' },
        ],
        x: 680,
        y: 150,
      },
      {
        id: 'n-microsoft',
        label: 'Microsoft Azure',
        type: 'company',
        roleOrSector: 'Hyperscale Buyer',
        origin: 'Redmond, WA',
        description:
          'Deploying $88B+ annualized infrastructure CapEx across multi-vendor NVIDIA and AMD accelerator fleets.',
        attributes: [
          { label: 'FY26 CapEx', value: '$88B+' },
          { label: 'YoY Growth', value: '+38%' },
        ],
        x: 70,
        y: 260,
      },
      {
        id: 'n-cowos',
        label: 'CoWoS-L Interposer',
        type: 'technology',
        roleOrSector: '2.5D Chiplet Packaging',
        origin: 'Fab 18 / AP6',
        description:
          'Local silicon interconnect packaging linking multi-reticle compute dies with surrounding HBM stacks.',
        attributes: [
          { label: 'Reticle Span', value: '3.3x+' },
          { label: 'Supply Status', value: 'Tight thru 2027' },
        ],
        x: 470,
        y: 95,
      },
      {
        id: 'n-hbm4',
        label: 'Hybrid-Bonded HBM4',
        type: 'technology',
        roleOrSector: '2048-Bit Memory Stack',
        origin: '5nm Foundry Base Die',
        description:
          '16-high DRAM stacks bonded onto logic base dies via copper hybrid bonding to manage 1,400W+ thermal envelopes.',
        attributes: [
          { label: 'Bus Width', value: '2048-bit' },
          { label: 'Bonding', value: 'Cu-Cu Hybrid' },
        ],
        x: 465,
        y: 410,
      },
      {
        id: 'n-cc-wei',
        label: 'C.C. Wei',
        type: 'person',
        roleOrSector: 'Chairman & CEO, TSMC',
        origin: 'Hsinchu, Taiwan',
        description:
          'Directs TSMC CoWoS-L expansion cadence and N2 wafer reservation allocation across merchant and custom ASIC customers.',
        attributes: [{ label: 'Organization', value: 'TSMC' }],
        x: 685,
        y: 345,
      },
      {
        id: 'n-jedec',
        label: 'Packaging Consortium',
        type: 'institution',
        roleOrSector: 'Standards & IP Body',
        origin: 'Global Industry',
        description:
          'Cross-foundry and memory standards working group defining 16-Hi HBM4 logic base die interfaces and thermal TSV specs.',
        attributes: [{ label: 'Spec Generation', value: 'HBM4 16-Hi' }],
        x: 685,
        y: 440,
      },
    ];

    const edges: GraphEdge[] = [
      {
        id: 'e-1',
        source: 'n-cc-wei',
        target: 'n-tsmc',
        relationship: 'STEERS_CAPACITY',
        summary: 'Oversees CoWoS-L line expansion and N2 custom ASIC allocation.',
        claims: [
          {
            id: 'c-1',
            statement: 'TSMC advanced packaging now exceeds 11.4% of total turnover.',
            evidence:
              'Q3 2026 earnings commentary highlights CoWoS-L demand outpacing supply through late 2027.',
            citationIndex: 1,
          },
        ],
      },
      {
        id: 'e-2',
        source: 'n-tsmc',
        target: 'n-cowos',
        relationship: 'OPERATES_BOTTLENECK',
        summary: 'CoWoS-L interposer capacity gates dual-reticle accelerator shipments.',
        claims: [
          {
            id: 'c-2',
            statement: 'Multi-reticle AI accelerators rely on dedicated CoWoS-L lines.',
            evidence: 'Fab 18 and AP6 expansions prioritize dual-die interposers.',
            citationIndex: 1,
          },
        ],
      },
      {
        id: 'e-3',
        source: 'n-nvidia',
        target: 'n-cowos',
        relationship: 'SECURES_ALLOCATION',
        summary: 'Commits $38.4B across HBM4 and CoWoS-L supply chains.',
        claims: [
          {
            id: 'c-3',
            statement: 'Non-cancelable purchase obligations reached $38.4B.',
            evidence:
              'Form 10-Q attributes obligation surge to long-lead HBM4 and CoWoS-L substrates.',
            citationIndex: 2,
          },
        ],
      },
      {
        id: 'e-4',
        source: 'n-nvidia',
        target: 'n-hbm4',
        relationship: 'DEPENDS_ON',
        summary: 'Blackwell Ultra 1,400W+ packages require 16-Hi hybrid-bonded HBM4.',
        claims: [
          {
            id: 'c-4',
            statement: 'Hybrid Cu-Cu bonding mitigates thermal spikes above 1,400W TDP.',
            evidence:
              'Patent filing details foundry logic base dies enabling near-memory collectives.',
            citationIndex: 3,
          },
        ],
      },
      {
        id: 'e-5',
        source: 'n-amd',
        target: 'n-hbm4',
        relationship: 'TRANSITIONS_TO',
        summary: 'MI350X CDNA 4 roadmap targets native FP4 throughput with 2048-bit memory.',
        claims: [
          {
            id: 'c-5',
            statement: 'MI350X delivers 2.4x inference gain per rack on 405B MoE models.',
            evidence: 'AMD technical whitepaper benchmarks CDNA 4 chiplets with ROCm 7.2.',
            citationIndex: 4,
          },
        ],
      },
      {
        id: 'e-6',
        source: 'n-tsmc',
        target: 'n-aws',
        relationship: 'FABRICATES_ASIC',
        summary: 'Hyperscale custom ASICs represent 34% of initial N2 reservations.',
        claims: [
          {
            id: 'c-6',
            statement: 'Trainium3 custom ASICs reduce reasoning token inference cost by 36%.',
            evidence:
              'AWS Annapurna Labs brief details 2nm/3nm ASIC co-design with optical switching.',
            citationIndex: 5,
          },
        ],
      },
      {
        id: 'e-7',
        source: 'n-microsoft',
        target: 'n-nvidia',
        relationship: 'PROCURES_RACKS',
        summary: 'Deploys liquid-cooled NVL72/NVL144 systems under $88B+ CapEx plan.',
        claims: [
          {
            id: 'c-7',
            statement: 'NVL72/144 rack-scale systems make up 62% of hyperscaler shipments.',
            evidence: 'Confirmed across NVIDIA 10-Q and Microsoft FY26 10-K.',
            citationIndex: 2,
          },
        ],
      },
      {
        id: 'e-8',
        source: 'n-microsoft',
        target: 'n-amd',
        relationship: 'DIVERSIFIES_WITH',
        summary: 'Adds MI350X inference capacity to hedge merchant GPU unit economics.',
        claims: [
          {
            id: 'c-8',
            statement: 'Hyperscalers pair custom/challenger silicon with liquid-cooled fleets.',
            evidence: 'Microsoft FY26 Form 10-K cites multi-vendor GPU and ASIC deployment.',
            citationIndex: 6,
          },
        ],
      },
      {
        id: 'e-9',
        source: 'n-jedec',
        target: 'n-hbm4',
        relationship: 'STANDARDIZES',
        summary: 'Defines 2048-bit base die logic interface and thermal TSV specs.',
        claims: [
          {
            id: 'c-9',
            statement: 'HBM4 base dies shift to 5nm foundry logic processes.',
            evidence: 'Consortium patent filing specifies integrated ECC telemetry.',
            citationIndex: 3,
          },
        ],
      },
    ];

    return {
      id: 'rep-silicon-2026',
      query: EXAMPLE_QUERIES[0].query,
      title: 'Custom AI Silicon & Advanced Packaging Bottlenecks (2026–2028)',
      subtitle:
        'Cross-ecosystem assessment of CoWoS-L interposer capacity, hybrid-bonded HBM4 transition, and hyperscaler ASIC unit economics.',
      generatedAt: '2026-12-08T13:15:00Z',
      coverageWindow: 'Q3 2026 – 2028 Forecast',
      executiveSummary: [
        {
          text: 'Hyperscaler compute strategy has bifurcated between rack-scale merchant GPU fabrics led by NVIDIA and 2nm/3nm custom inference ASICs led by AWS Annapurna Labs. Across both tracks, ',
        },
        {
          text: 'TSMC CoWoS-L 2.5D packaging and hybrid-bonded HBM4 base dies—not front-end wafer lithography—represent the binding supply bottleneck through late 2027',
          citations: [1, 2, 3],
        },
        {
          text: '. While NVIDIA locks in multi-billion-dollar supply commitments for NVL144 rack deployments, hyperscalers are simultaneously scaling AMD Instinct MI350X and custom optical ASIC pods to compress inference unit costs by up to 36%',
          citations: [4, 5, 6],
        },
        { text: '.' },
      ],
      keyFindings: [
        {
          id: 'kf-1',
          title: 'Packaging Overturns Lithography as Primary Bottleneck',
          detail:
            'TSMC advanced packaging now exceeds 11.4% of turnover, with dual-reticle CoWoS-L interposers gating global accelerator deliveries through 2027.',
          citationIndices: [1],
        },
        {
          id: 'kf-2',
          title: 'HBM4 Moves Memory Onto Foundry Logic Base Dies',
          detail:
            '16-Hi HBM4 stacks transition to 5nm logic base dies with 2048-bit copper hybrid bonding to sustain 1,400W+ package thermal limits.',
          citationIndices: [3],
        },
        {
          id: 'kf-3',
          title: 'Inference Economics Drive Multi-Vendor Silicon Portfolios',
          detail:
            'Native FP4 execution on AMD MI350X (2.4x gain) and AWS Trainium3 optical pods (-36% cost) erode single-vendor inference margins.',
          citationIndices: [4, 5],
        },
      ],
      sections: [
        {
          id: 'sec-packaging',
          number: '01',
          title: 'CoWoS-L Interposer & HBM4 Supply Chain Dynamics',
          highlightedFinding: {
            label: 'Critical Bottleneck Signal',
            text: 'NVIDIA non-cancelable purchase obligations surged to $38.4B specifically to secure long-lead HBM4 DRAM stacks and CoWoS-L substrates ahead of 2027 cluster deliveries.',
            citations: [2],
          },
          subsections: [
            {
              id: 'sub-cowos',
              title: '1.1 Multi-Reticle Interposer Constraints at TSMC',
              paragraphs: [
                [
                  {
                    text: 'Multi-reticle AI accelerators require local silicon interconnect (CoWoS-L) bridges embedded inside large organic substrates. TSMC management confirmed in Q3 2026 that advanced packaging lines remain supply-constrained through late 2027 even as Fab 18 and AP6 capacity expands',
                    citations: [1],
                  },
                  {
                    text: '. Simultaneously, hyperscale custom ASICs already represent 34% of initial leading-edge N2 wafer reservations, intensifying competition for shared packaging slots',
                    citations: [1],
                  },
                  { text: '.' },
                ],
              ],
              claims: [
                {
                  id: 'cl-1',
                  claim: 'Custom ASICs now command over one-third of leading-edge N2 capacity reservations.',
                  evidence: 'TSMC Q3 2026 earnings transcript reports 34% initial N2 share for hyperscale custom silicon.',
                  citationIndices: [1],
                },
                {
                  id: 'cl-2',
                  claim: 'CoWoS-L demand outpaces available OSAT and foundry assembly lines into late 2027.',
                  evidence: 'Advanced packaging crossed 11.4% of total TSMC turnover in Q3 2026.',
                  citationIndices: [1],
                },
              ],
            },
            {
              id: 'sub-hbm4',
              title: '1.2 Logic Base Dies & Thermal Hybrid Bonding in HBM4',
              paragraphs: [
                [
                  {
                    text: 'Memory bandwidth—not raw tensor FLOPs—now caps autoregressive inference throughput. HBM4 addresses this by doubling bus width to 2048 bits and fabricating the bottom base die on a 5nm foundry logic node',
                    citations: [3],
                  },
                  {
                    text: '. Copper-to-copper hybrid bonding replaces conventional micro-bumps to curb thermal resistance spikes across 1,400W+ TDP packages',
                    citations: [3],
                  },
                  { text: '.' },
                ],
              ],
              claims: [
                {
                  id: 'cl-3',
                  claim: 'HBM4 base dies introduce near-memory collective reduction primitives.',
                  evidence: 'USPTO consortium filing details logic-node base dies integrated with ECC telemetry.',
                  citationIndices: [3],
                },
              ],
            },
          ],
        },
        {
          id: 'sec-challengers',
          number: '02',
          title: 'Rack-Scale Coherent Fabrics vs. Hyperscaler ASIC Diversification',
          subsections: [
            {
              id: 'sub-nvlink',
              title: '2.1 NVIDIA Rack-Scale Lock-In vs. Open UALink Challengers',
              paragraphs: [
                [
                  {
                    text: 'NVIDIA has shifted hyperscaler deliveries from discrete GPUs toward integrated liquid-cooled NVL72 and NVL144 racks, which comprised 62% of hyperscaler shipments in Q3 2026',
                    citations: [2],
                  },
                  {
                    text: '. To counter rack-level lock-in, AMD paired CDNA 4 chiplets and native FP4 units in the MI350X with open UALink fabrics and ROCm 7.2 kernel parity, achieving a 2.4x inference gain per rack unit on 405B MoE workloads',
                    citations: [4],
                  },
                  { text: '.' },
                ],
              ],
              claims: [
                {
                  id: 'cl-4',
                  claim: 'Liquid-cooled rack-scale systems dominate NVIDIA hyperscaler revenue mix.',
                  evidence: 'Form 10-Q reports 62% NVL72/NVL144 shipment share.',
                  citationIndices: [2],
                },
              ],
            },
            {
              id: 'sub-asic',
              title: '2.2 Hyperscale Custom Silicon Unit Economics',
              paragraphs: [
                [
                  {
                    text: 'Hyperscalers are deploying over $88B in annualized CapEx across diversified GPU and custom ASIC fleets',
                    citations: [6],
                  },
                  {
                    text: '. AWS Annapurna Labs demonstrated that co-designing 2nm/3nm Trainium3 pods with direct optical circuit switching cuts inference costs per million reasoning tokens by 36% relative to merchant accelerators',
                    citations: [5],
                  },
                  { text: '.' },
                ],
              ],
              claims: [
                {
                  id: 'cl-5',
                  claim: 'Optical circuit switching eliminates two tiers of copper top-of-rack switching.',
                  evidence: 'AWS Trainium3 UltraServer brief documents 100k+ chip optical pods.',
                  citationIndices: [5],
                },
              ],
            },
          ],
        },
      ],
      researchGaps: [
        {
          id: 'gap-1',
          topic: 'HBM4 Yield Curves at 16-High Stacking',
          detail:
            'Public filings do not yet disclose commercial wafer yield parity between Samsung, SK hynix, and Micron on 16-Hi hybrid-bonded HBM4 stacks under 1,400W+ thermal loads.',
          missingEvidenceType: 'Foundry Yield Audit / OSAT Telemetry',
        },
        {
          id: 'gap-2',
          topic: 'External Customer Economics on Trainium3',
          detail:
            'Reported 36% inference cost savings reflect internal AWS/Anthropic workloads; third-party multi-tenant cloud pricing parity remains unverified.',
          missingEvidenceType: 'Independent Cloud Benchmark',
        },
      ],
      references,
      knowledgeGraph: {
        reportId: 'rep-silicon-2026',
        queryFocus: 'Custom AI Silicon & CoWoS-L Packaging Supply',
        nodes,
        edges,
      },
    };
  })(),

  'eq-inference': (() => {
    const { references } = reindexReferences([
      SHARED_REFERENCES.deepmindTtc,
      SHARED_REFERENCES.cerebrasWse,
      SHARED_REFERENCES.openaiEval,
      SHARED_REFERENCES.anthropicSafety,
      SHARED_REFERENCES.awsTrainium,
    ]);

    const nodes: GraphNode[] = [
      {
        id: 'n-ttc',
        label: 'Test-Time Search',
        type: 'technology',
        roleOrSector: 'Adaptive Inference Scaling',
        origin: 'Cross-Lab Paradigm',
        description:
          'Allocating dynamic tree-search compute and verifier passes during inference rather than uniform dense token generation.',
        attributes: [
          { label: 'FLOP Savings', value: '-44%' },
          { label: 'Token Horizon', value: '16k–32k' },
        ],
        x: 420,
        y: 250,
      },
      {
        id: 'n-moe',
        label: 'Sparse MoE Policy',
        type: 'technology',
        roleOrSector: 'Routed Sub-Networks',
        origin: 'Frontier Architecture',
        description:
          '70B–400B parameter Mixture-of-Experts models activating small parameter subsets per token.',
        attributes: [{ label: 'Routine Routing', value: '78% tasks' }],
        x: 420,
        y: 410,
      },
      {
        id: 'n-deepmind',
        label: 'Google DeepMind',
        type: 'company',
        roleOrSector: 'Frontier AI Lab',
        origin: 'London, UK',
        description:
          'Demonstrated 70B sparse MoE + adaptive search matching 1.2T dense models at 44% fewer FLOPs.',
        attributes: [{ label: 'Baseline Match', value: '1.2T Dense' }],
        x: 180,
        y: 170,
      },
      {
        id: 'n-openai',
        label: 'OpenAI',
        type: 'company',
        roleOrSector: 'Enterprise Reasoning',
        origin: 'San Francisco, CA',
        description:
          'Production routing architectures splitting distilled extraction from deep reasoning exception adjudication.',
        attributes: [{ label: 'Distilled Route', value: '78% traffic' }],
        x: 180,
        y: 360,
      },
      {
        id: 'n-cerebras',
        label: 'Cerebras Systems',
        type: 'company',
        roleOrSector: 'Wafer-Scale Inference',
        origin: 'Sunnyvale, CA',
        description:
          'On-wafer SRAM fabric eliminating HBM bandwidth ceilings on long autoregressive reasoning chains.',
        attributes: [{ label: 'Throughput', value: '2,400+ tok/s' }],
        x: 680,
        y: 170,
      },
      {
        id: 'n-anthropic',
        label: 'Anthropic',
        type: 'company',
        roleOrSector: 'Alignment & Oversight',
        origin: 'San Francisco, CA',
        description:
          'Evaluates verifier-guided hidden reasoning budgets up to 32k tokens on regulatory audits.',
        attributes: [{ label: 'Budget Ceiling', value: '32k tokens' }],
        x: 680,
        y: 360,
      },
      {
        id: 'n-hassabis',
        label: 'Demis Hassabis',
        type: 'person',
        roleOrSector: 'CEO, Google DeepMind',
        origin: 'London, UK',
        description: 'Co-author on adaptive test-time scaling laws for scientific discovery.',
        attributes: [{ label: 'Focus', value: 'Tree Search' }],
        x: 60,
        y: 75,
      },
      {
        id: 'n-feldman',
        label: 'Andrew Feldman',
        type: 'person',
        roleOrSector: 'CEO, Cerebras',
        origin: 'Sunnyvale, CA',
        description: 'Architecting wafer-scale SRAM pipelines for sequential chain-of-thought decoding.',
        attributes: [{ label: 'Focus', value: 'SRAM Bandwidth' }],
        x: 800,
        y: 75,
      },
    ];

    const edges: GraphEdge[] = [
      {
        id: 'ei-1',
        source: 'n-hassabis',
        target: 'n-deepmind',
        relationship: 'LEADS',
        summary: 'Directs adaptive search and formal verification research.',
        claims: [
          {
            id: 'ci-1',
            statement: 'Dynamic verifier tree search reduces total FLOPs by 44% vs 1.2T dense models.',
            evidence: 'Google DeepMind scaling law study across formal theorems and materials.',
            citationIndex: 1,
          },
        ],
      },
      {
        id: 'ei-2',
        source: 'n-deepmind',
        target: 'n-ttc',
        relationship: 'ADVANCES',
        summary: 'Pairs uncertainty estimators with adaptive branching search.',
        claims: [
          {
            id: 'ci-2',
            statement: 'Uncertainty-calibrated branching outperforms uniform token generation.',
            evidence: '70B policy matches 1.2T dense baselines.',
            citationIndex: 1,
          },
        ],
      },
      {
        id: 'ei-3',
        source: 'n-deepmind',
        target: 'n-moe',
        relationship: 'PAIRS_WITH',
        summary: 'Combines sparse MoE policies with verifier-guided search.',
        claims: [
          {
            id: 'ci-3',
            statement: 'Sparse MoE lowers active parameter FLOPs per search rollout.',
            evidence: 'DeepMind adaptive search benchmarks.',
            citationIndex: 1,
          },
        ],
      },
      {
        id: 'ei-4',
        source: 'n-feldman',
        target: 'n-cerebras',
        relationship: 'LEADS',
        summary: 'Pioneers wafer-scale SRAM inference for sequential decoding.',
        claims: [
          {
            id: 'ci-4',
            statement: 'On-wafer SRAM sustains 2,400+ tok/s on 70B reasoning chains.',
            evidence: 'Cerebras Systems latency brief on 16k-token reasoning workloads.',
            citationIndex: 2,
          },
        ],
      },
      {
        id: 'ei-5',
        source: 'n-cerebras',
        target: 'n-ttc',
        relationship: 'ACCELERATES',
        summary: 'Removes off-package HBM hops for memory-bound reasoning streams.',
        claims: [
          {
            id: 'ci-5',
            statement: 'Memory-bandwidth-bound decoding dominates interactive reasoning UX.',
            evidence: 'Benchmark across 500 to 16,000 token chains.',
            citationIndex: 2,
          },
        ],
      },
      {
        id: 'ei-6',
        source: 'n-openai',
        target: 'n-moe',
        relationship: 'ROUTES_TRAFFIC_TO',
        summary: 'Routes 78% of routine enterprise tasks to distilled sparse models.',
        claims: [
          {
            id: 'ci-6',
            statement: '78% of routine extraction runs on sparse models; 22% escalates to deep reasoning.',
            evidence: 'OpenAI Applied Research enterprise telemetry study.',
            citationIndex: 3,
          },
        ],
      },
      {
        id: 'ei-7',
        source: 'n-anthropic',
        target: 'n-ttc',
        relationship: 'CALIBRATES',
        summary: 'Measures hallucination decay up to 32k hidden reasoning tokens.',
        claims: [
          {
            id: 'ci-7',
            statement: 'Hallucination rates decline up to 32k reasoning tokens with process verifiers.',
            evidence: 'Anthropic Alignment Group audit benchmark.',
            citationIndex: 4,
          },
        ],
      },
    ];

    return {
      id: 'rep-inference-2026',
      query: EXAMPLE_QUERIES[1].query,
      title: 'Test-Time Compute Scaling & Sparse Inference Economics',
      subtitle:
        'Evaluation of verifier-guided search, sparse MoE traffic routing, and memory-bandwidth ceilings across frontier inference stacks.',
      generatedAt: '2026-12-08T11:40:00Z',
      coverageWindow: 'H2 2026 Architecture Synthesis',
      executiveSummary: [
        {
          text: 'Frontier AI labs have pivoted incremental compute investment from monolithic pre-training parameter counts toward ',
        },
        {
          text: 'adaptive test-time search paired with sparse Mixture-of-Experts (MoE) policies',
          citations: [1, 3],
        },
        {
          text: '. Empirical benchmarks show 70B sparse models with verifier-guided search matching 1.2T dense baselines at 44% fewer FLOPs, while shifting hardware bottlenecks decisively onto memory bandwidth and KV-cache pooling',
          citations: [1, 2, 3],
        },
        { text: '.' },
      ],
      keyFindings: [
        {
          id: 'kfi-1',
          title: '44% FLOP Compression via Adaptive Search',
          detail:
            'Uncertainty-calibrated tree search allows 70B sparse policies to match 1.2T dense models on formal verification.',
          citationIndices: [1],
        },
        {
          id: 'kfi-2',
          title: 'Tiered Enterprise Inference Routing',
          detail:
            'Production workloads route 78% of extraction tasks to distilled sparse models, reserving deep reasoning for exceptions.',
          citationIndices: [3],
        },
        {
          id: 'kfi-3',
          title: 'Memory Bandwidth Gates Reasoning Latency',
          detail:
            '16k-token reasoning chains bottleneck HBM round-trips, favoring on-wafer SRAM (2,400+ tok/s) or coherent KV-cache fabrics.',
          citationIndices: [2, 3],
        },
      ],
      sections: [
        {
          id: 'sec-ttc-laws',
          number: '01',
          title: 'Adaptive Test-Time Scaling vs. Dense Parameter Growth',
          highlightedFinding: {
            label: 'Architecture Shift',
            text: 'Calibrated uncertainty estimators allocate branching search only at high-entropy steps, capturing 44% FLOP savings over brute-force dense models.',
            citations: [1],
          },
          subsections: [
            {
              id: 'sub-search',
              title: '1.1 Verifier-Guided Rollouts & Diminishing Returns',
              paragraphs: [
                [
                  {
                    text: 'Google DeepMind demonstrated that pairing a 70B sparse MoE policy with dynamic tree search equals 1.2T dense parameter baselines on theorem proving and materials discovery',
                    citations: [1],
                  },
                  {
                    text: '. Concurrently, Anthropic research shows hallucination rates drop steadily up to 32k hidden reasoning tokens when intermediate steps undergo constitutional verification',
                    citations: [4],
                  },
                  { text: '.' },
                ],
              ],
              claims: [
                {
                  id: 'cli-1',
                  claim: 'Dynamic tree search reduces total FLOP expenditure by 44% on formal tasks.',
                  evidence: 'DeepMind adaptive scaling paper comparing 70B+search vs 1.2T dense.',
                  citationIndices: [1],
                },
                {
                  id: 'cli-2',
                  claim: 'Reasoning token utility plateaus near 32k tokens on regulatory audits.',
                  evidence: 'Anthropic oversight evaluation across multi-document sandboxes.',
                  citationIndices: [4],
                },
              ],
            },
          ],
        },
        {
          id: 'sec-hw-bottleneck',
          number: '02',
          title: 'Hardware Implications: Bandwidth Ceilings & Optical Pods',
          subsections: [
            {
              id: 'sub-bw',
              title: '2.1 Sequential Decoding Bottlenecks & Specialized Fabrics',
              paragraphs: [
                [
                  {
                    text: 'Because autoregressive reasoning chains stretch from 500 to 16,000+ tokens, inference becomes strictly memory-bandwidth bound. Cerebras wafer-scale SRAM eliminates off-package HBM hops to hit 2,400+ tokens/sec per stream',
                    citations: [2],
                  },
                  {
                    text: ', while OpenAI and AWS rely on high-speed NVLink KV-cache pooling and optical ASIC pods to keep cost-per-verified-outcome competitive',
                    citations: [3, 5],
                  },
                  { text: '.' },
                ],
              ],
              claims: [
                {
                  id: 'cli-3',
                  claim: 'Enterprise routers offload 78% of standard tasks to distilled sparse models.',
                  evidence: 'OpenAI Applied Research production telemetry study.',
                  citationIndices: [3],
                },
              ],
            },
          ],
        },
      ],
      researchGaps: [
        {
          id: 'gapi-1',
          topic: 'Standardized Cost-Per-Verified-Outcome Benchmarks',
          detail:
            'Vendors report raw tokens/sec or single-task pass rates rather than normalized dollar cost per audited enterprise workflow completion.',
          missingEvidenceType: 'Cross-Provider Production Cost Audit',
        },
      ],
      references,
      knowledgeGraph: {
        reportId: 'rep-inference-2026',
        queryFocus: 'Test-Time Compute & Sparse Inference Architecture',
        nodes,
        edges,
      },
    };
  })(),

  'eq-power': (() => {
    const { references } = reindexReferences([
      SHARED_REFERENCES.fercGrid,
      SHARED_REFERENCES.msft10k,
      SHARED_REFERENCES.awsTrainium,
      SHARED_REFERENCES.nvda10q,
    ]);

    const nodes: GraphNode[] = [
      {
        id: 'np-ferc',
        label: 'FERC / NERC',
        type: 'institution',
        roleOrSector: 'Grid Regulator',
        origin: 'North America',
        description:
          'Monitors bulk power reliability across 42 GW of queued hyperscale interconnection requests.',
        attributes: [{ label: 'Queued Load', value: '42 GW' }],
        x: 430,
        y: 120,
      },
      {
        id: 'np-grid',
        label: 'Substation Transformers',
        type: 'technology',
        roleOrSector: 'High-Voltage Equipment',
        origin: '110–145 wk lead',
        description:
          'Large-step high-voltage transformers gating greenfield PJM and ERCOT data center energization.',
        attributes: [{ label: 'Lead Time', value: '110–145 wks' }],
        x: 430,
        y: 280,
      },
      {
        id: 'np-msft',
        label: 'Microsoft',
        type: 'company',
        roleOrSector: 'Hyperscale Power Buyer',
        origin: 'Redmond, WA',
        description:
          'Securing 15-year nuclear and geothermal baseload PPAs to back $88B+ cloud CapEx.',
        attributes: [{ label: 'PPA Term', value: '15 Years' }],
        x: 190,
        y: 240,
      },
      {
        id: 'np-aws',
        label: 'AWS',
        type: 'company',
        roleOrSector: 'Hyperscale Operator',
        origin: 'Seattle, WA',
        description:
          'Optimizing compute per constrained megawatt via custom Trainium3 optical switching.',
        attributes: [{ label: 'Pod Scale', value: '100k+ chips' }],
        x: 680,
        y: 240,
      },
      {
        id: 'np-nvidia',
        label: 'NVL144 Liquid Racks',
        type: 'technology',
        roleOrSector: '120kW+ Rack Density',
        origin: 'Data Center Tier',
        description:
          'High-density liquid-cooled accelerator racks requiring >300 MW campus ramp-rate controls.',
        attributes: [{ label: 'Shipment Mix', value: '62%' }],
        x: 430,
        y: 420,
      },
    ];

    const edges: GraphEdge[] = [
      {
        id: 'ep-1',
        source: 'np-ferc',
        target: 'np-grid',
        relationship: 'TRACKS_BACKLOG',
        summary: 'Documents 110–145 week transformer delivery bottlenecks.',
        claims: [
          {
            id: 'cp-1',
            statement: '42 GW of hyperscale load sits in North American queues.',
            evidence: 'FERC/NERC Grid Reliability Task Force report.',
            citationIndex: 1,
          },
        ],
      },
      {
        id: 'ep-2',
        source: 'np-msft',
        target: 'np-grid',
        relationship: 'BYPASSES_VIA_PPA',
        summary: 'Targets brownfield interconnects and nuclear/geothermal PPAs.',
        claims: [
          {
            id: 'cp-2',
            statement: '15-year clean baseload PPAs de-risk 2027–2030 campus energization.',
            evidence: 'Microsoft FY26 Form 10-K.',
            citationIndex: 2,
          },
        ],
      },
      {
        id: 'ep-3',
        source: 'np-msft',
        target: 'np-nvidia',
        relationship: 'DEPLOYS',
        summary: 'Expands liquid-cooled cluster density across PJM and ERCOT.',
        claims: [
          {
            id: 'cp-3',
            statement: 'CapEx grew 38% YoY weighted toward liquid-cooled shells.',
            evidence: 'Microsoft FY26 Form 10-K.',
            citationIndex: 2,
          },
        ],
      },
      {
        id: 'ep-4',
        source: 'np-aws',
        target: 'np-nvidia',
        relationship: 'OFFSETS_WATTS_WITH_ASIC',
        summary: 'Custom silicon optical switching reduces power draw per token.',
        claims: [
          {
            id: 'cp-4',
            statement: 'Trainium3 pods cut inference energy and cost by 36%.',
            evidence: 'AWS Annapurna Labs brief.',
            citationIndex: 3,
          },
        ],
      },
    ];

    return {
      id: 'rep-power-2026',
      query: EXAMPLE_QUERIES[2].query,
      title: 'Hyperscale Power Constraints & Grid Interconnection Dynamics',
      subtitle:
        'Assessment of 42 GW interconnection queues, 145-week transformer lead times, and behind-the-meter baseload strategies.',
      generatedAt: '2026-12-08T09:15:00Z',
      coverageWindow: '2026–2030 Infrastructure Outlook',
      executiveSummary: [
        {
          text: 'High-voltage substation transformer lead times (110–145 weeks) and 42 GW of queued utility load have overtaken silicon supply as the gating constraint for 300 MW+ AI training campuses',
          citations: [1],
        },
        {
          text: '. Hyperscalers are responding with 15-year nuclear and geothermal power purchase agreements across PJM and ERCOT while deploying higher-efficiency custom optical silicon',
          citations: [2, 3],
        },
        { text: '.' },
      ],
      keyFindings: [
        {
          id: 'kfp-1',
          title: '110–145 Week Transformer Lead Times',
          detail:
            'Large-step substation transformer backlogs push greenfield utility energization past 2028.',
          citationIndices: [1],
        },
        {
          id: 'kfp-2',
          title: 'Mandatory Cluster Ramp-Rate Controls',
          detail:
            'Utilities increasingly mandate coordinated cluster ramp-rate dampening for campuses exceeding 300 MW.',
          citationIndices: [1],
        },
      ],
      sections: [
        {
          id: 'sec-grid',
          number: '01',
          title: 'Bulk Power Queues & Behind-the-Meter Baseload',
          highlightedFinding: {
            label: 'Grid Reality',
            text: '42 GW of hyperscale load across PJM, ERCOT, and MISO is forcing a pivot to brownfield industrial interconnects and co-located nuclear restarts.',
            citations: [1, 2],
          },
          subsections: [
            {
              id: 'sub-ppa',
              title: '1.1 Substation Backlogs & 15-Year Nuclear PPAs',
              paragraphs: [
                [
                  {
                    text: 'FERC/NERC task force data confirms transformer delivery delays of 110 to 145 weeks',
                    citations: [1],
                  },
                  {
                    text: '. Microsoft expanded CapEx 38% YoY to $88B+ while locking in 15-year clean baseload contracts to insulate 2027–2030 cluster timelines',
                    citations: [2],
                  },
                  {
                    text: ', as liquid-cooled NVL144 racks push cluster power density dramatically higher',
                    citations: [4],
                  },
                  { text: '.' },
                ],
              ],
              claims: [
                {
                  id: 'clp-1',
                  claim: '300 MW+ facilities require utility-approved ramp-rate controls.',
                  evidence: 'NERC/FERC 2026 hyperscale load study.',
                  citationIndices: [1],
                },
              ],
            },
          ],
        },
      ],
      researchGaps: [
        {
          id: 'gapp-1',
          topic: 'Behind-the-Meter Tariff Rulings',
          detail:
            'Pending FERC cost-allocation rulings on co-located nuclear plants create regulatory uncertainty for 2028 behind-the-meter contracts.',
          missingEvidenceType: 'Final FERC Tariff Order',
        },
      ],
      references,
      knowledgeGraph: {
        reportId: 'rep-power-2026',
        queryFocus: 'Power Grid Interconnection & Hyperscale Energization',
        nodes,
        edges,
      },
    };
  })(),

  'eq-agents': (() => {
    const { references } = reindexReferences([
      SHARED_REFERENCES.anthropicSafety,
      SHARED_REFERENCES.euAiAct,
      SHARED_REFERENCES.openaiEval,
    ]);

    const nodes: GraphNode[] = [
      {
        id: 'na-anthropic',
        label: 'Anthropic',
        type: 'company',
        roleOrSector: 'Safety & Enterprise Lab',
        origin: 'San Francisco, CA',
        description:
          'Develops intermediate constitutional verifier passes for long-horizon tool-using agents.',
        attributes: [{ label: 'Risk Reduction', value: '-87%' }],
        x: 200,
        y: 230,
      },
      {
        id: 'na-const',
        label: 'Tool-Boundary Verifier',
        type: 'technology',
        roleOrSector: 'Process Supervision',
        origin: 'Runtime Guardrail',
        description:
          'Lightweight policy verification inserted prior to every state-mutating API or database tool call.',
        attributes: [{ label: 'Mutation Drop', value: '87%' }],
        x: 450,
        y: 160,
      },
      {
        id: 'na-eu',
        label: 'EU AI Office',
        type: 'institution',
        roleOrSector: 'Regulatory Authority',
        origin: 'Brussels, EU',
        description:
          'Enforces Annex III trace logging, deterministic overrides, and post-training RL compute reporting.',
        attributes: [{ label: 'Scope', value: 'Annex III' }],
        x: 700,
        y: 230,
      },
      {
        id: 'na-openai',
        label: 'OpenAI',
        type: 'company',
        roleOrSector: 'Enterprise Workflows',
        origin: 'San Francisco, CA',
        description:
          'Operates structured verification pipelines for financial reconciliation and compliance review.',
        attributes: [{ label: 'Verification', value: 'Structured' }],
        x: 450,
        y: 350,
      },
    ];

    const edges: GraphEdge[] = [
      {
        id: 'ea-1',
        source: 'na-anthropic',
        target: 'na-const',
        relationship: 'IMPLEMENTS',
        summary: 'Inserts verifier gates at intermediate tool boundaries.',
        claims: [
          {
            id: 'ca-1',
            statement: 'Boundary verification reduces unauthorized mutations by 87%.',
            evidence: 'Anthropic Alignment Group multi-step sandbox benchmark.',
            citationIndex: 1,
          },
        ],
      },
      {
        id: 'ea-2',
        source: 'na-eu',
        target: 'na-const',
        relationship: 'MANDATES_TRACEABILITY',
        summary: 'Requires immutable tool-invocation logs and deterministic override hooks.',
        claims: [
          {
            id: 'ca-2',
            statement: 'Annex III high-risk workflows require deterministic override controls.',
            evidence: 'European AI Office implementing guidelines (Oct 2026).',
            citationIndex: 2,
          },
        ],
      },
      {
        id: 'ea-3',
        source: 'na-openai',
        target: 'na-eu',
        relationship: 'REPORTS_COMPUTE_TO',
        summary: 'Subject to cumulative pre-training and RL post-training FLOP reporting.',
        claims: [
          {
            id: 'ca-3',
            statement: 'Systemic compute thresholds now include post-training RL FLOPs.',
            evidence: 'EU AI Office implementing rules.',
            citationIndex: 2,
          },
        ],
      },
    ];

    return {
      id: 'rep-agents-2026',
      query: EXAMPLE_QUERIES[3].query,
      title: 'Regulated Enterprise Agents & Verifiable Alignment Provenance',
      subtitle:
        'Analysis of tool-boundary constitutional guardrails, immutable execution logs, and European AI Office compliance mandates.',
      generatedAt: '2026-12-07T16:50:00Z',
      coverageWindow: '2026 Regulatory & Production Audit',
      executiveSummary: [
        {
          text: 'Enterprise deployment of autonomous tool-using agents in finance and critical infrastructure now turns on ',
        },
        {
          text: 'step-level tool-boundary verification and immutable audit provenance',
          citations: [1, 2],
        },
        {
          text: ' rather than raw benchmark accuracy. Lightweight intermediate verifiers cut unauthorized state mutations by 87% while satisfying EU AI Office Annex III override mandates',
          citations: [1, 2, 3],
        },
        { text: '.' },
      ],
      keyFindings: [
        {
          id: 'kfa-1',
          title: '87% Drop in Unauthorized Tool Mutations',
          detail:
            'Pre-execution boundary verifiers dramatically outperform post-hoc output moderation in live API sandboxes.',
          citationIndices: [1],
        },
        {
          id: 'kfa-2',
          title: 'Post-Training RL Included in EU Thresholds',
          detail:
            'EU AI Office rules count cumulative reinforcement learning FLOPs alongside pre-training compute.',
          citationIndices: [2],
        },
      ],
      sections: [
        {
          id: 'sec-guardrails',
          number: '01',
          title: 'Process-Supervised Guardrails & Regulatory Traceability',
          subsections: [
            {
              id: 'sub-boundary',
              title: '1.1 Boundary Verification & Immutable Trace Logs',
              paragraphs: [
                [
                  {
                    text: 'Post-hoc filtering fails when an agent executes a database write mid-reasoning. Inserting constitutional verifier checks before every state-mutating tool invocation cuts unauthorized changes by 87%',
                    citations: [1],
                  },
                  {
                    text: ', aligning directly with EU AI Office mandates for immutable tool-invocation provenance and deterministic overrides',
                    citations: [2],
                  },
                  { text: '.' },
                ],
              ],
              claims: [
                {
                  id: 'cla-1',
                  claim: 'Annex III deployments require replayable tool-invocation audit logs.',
                  evidence: 'European Commission Directorate-General CNECT guidelines.',
                  citationIndices: [2],
                },
              ],
            },
          ],
        },
      ],
      researchGaps: [
        {
          id: 'gapa-1',
          topic: 'Verifier Latency Under Multi-Agent Handoffs',
          detail:
            'Published evaluations measure single-agent tool loops; latency overhead across multi-agent orchestration meshes remains largely undocumented.',
          missingEvidenceType: 'Multi-Agent Production Telemetry',
        },
      ],
      references,
      knowledgeGraph: {
        reportId: 'rep-agents-2026',
        queryFocus: 'Enterprise Agent Governance & Boundary Verification',
        nodes,
        edges,
      },
    };
  })(),
};

export function synthesizeCustomReport(queryText: string): ResearchReport {
  const tokens = queryText
    .toLowerCase()
    .split(/\s+/)
    .filter((t) => t.length > 2);

  const allRefs = Object.values(SHARED_REFERENCES);
  const rankedRefs = allRefs
    .map((ref) => {
      const hay = `${ref.title} ${ref.domain} ${ref.excerpt} ${ref.publisher}`.toLowerCase();
      const score = tokens.reduce((acc, tok) => (hay.includes(tok) ? acc + 1 : acc), 0);
      return { ref, score };
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, 4)
    .map((r) => r.ref);

  const { references } = reindexReferences(rankedRefs);

  // Pull a cohesive, query-relevant subgraph by picking from the best-matching preset graph
  const presetMatch =
    Object.values(PRESET_REPORTS)
      .map((rep) => {
        const hay = `${rep.title} ${rep.subtitle} ${rep.query}`.toLowerCase();
        const score = tokens.reduce((acc, tok) => (hay.includes(tok) ? acc + 1 : acc), 0);
        return { rep, score };
      })
      .sort((a, b) => b.score - a.score)[0]?.rep ?? PRESET_REPORTS['eq-silicon'];

  const shortTitle =
    queryText.trim().length > 74
      ? `${queryText.trim().slice(0, 74)}…`
      : queryText.trim();

  return {
    id: `rep-custom-${Date.now()}`,
    query: queryText.trim(),
    title: `Intelligence Briefing: ${shortTitle}`,
    subtitle: `Neo4j graph synthesis and cross-source evidence extraction across ${references.length} primary references.`,
    generatedAt: new Date().toISOString(),
    coverageWindow: '2026 Corpus Synthesis',
    executiveSummary: [
      {
        text: `Cross-referencing ingested filings, technical papers, and regulatory dossiers against "${queryText.trim()}" surfaces primary structural dependencies across ${references[0]?.domain ?? 'AI infrastructure'} and ${references[1]?.domain ?? 'model deployment'}`,
        citations: [1, 2],
      },
      {
        text: `. Available evidence highlights tight coupling between hardware supply constraints, inference efficiency architectures, and enterprise governance requirements`,
        citations: [3, 4],
      },
      { text: '.' },
    ],
    keyFindings: [
      {
        id: 'kfc-1',
        title: `Primary Signal: ${references[0]?.domain ?? 'Core Infrastructure'}`,
        detail: references[0]?.excerpt ?? 'Primary source evidence extracted from corpus.',
        citationIndices: [1],
      },
      {
        id: 'kfc-2',
        title: `Secondary Corroboration: ${references[1]?.domain ?? 'Adjacent Systems'}`,
        detail: references[1]?.excerpt ?? 'Supporting filing corroborates supply and cost constraints.',
        citationIndices: [2],
      },
    ],
    sections: [
      {
        id: 'secc-1',
        number: '01',
        title: 'Synthesized Evidence & Entity Dependencies',
        highlightedFinding: {
          label: 'Corpus Convergence',
          text: references[0]?.excerpt ?? 'Key evidence converges across technical and regulatory disclosures.',
          citations: [1],
        },
        subsections: [
          {
            id: 'subc-1',
            title: '1.1 Primary Source Claims & Operational Context',
            paragraphs: [
              [
                {
                  text: `Analysis of ${references[0]?.publisher} disclosures confirms material shifts in capital and technical allocation`,
                  citations: [1],
                },
                {
                  text: `, reinforced by independent findings from ${references[1]?.publisher} and ${references[2]?.publisher}`,
                  citations: [2, 3],
                },
                { text: '.' },
              ],
            ],
            claims: references.slice(0, 3).map((ref, idx) => ({
              id: `clc-${idx + 1}`,
              claim: `${ref.publisher} (${ref.sourceType}) establishes benchmark evidence in ${ref.domain}.`,
              evidence: ref.excerpt,
              citationIndices: [ref.index],
            })),
          },
        ],
      },
    ],
    researchGaps: [
      {
        id: 'gapc-1',
        topic: 'Live FastAPI & Neo4j Corpus Expansion',
        detail:
          'This preview synthesis draws from the local structured intelligence corpus. Connect the FastAPI Neo4j endpoint to traverse live multi-hop entity neighborhoods for bespoke queries.',
        missingEvidenceType: 'Live Neo4j Subgraph Traversal',
      },
    ],
    references,
    knowledgeGraph: {
      ...presetMatch.knowledgeGraph,
      reportId: `rep-custom-${Date.now()}`,
      queryFocus: shortTitle,
    },
  };
}
