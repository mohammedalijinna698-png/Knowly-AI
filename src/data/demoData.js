export const INITIAL_USER_PROFILE = {
  name: 'Alex Morgan',
  email: 'alex.morgan@knowly.ai',
  role: 'Product Researcher',
  bio: 'Organizing product strategy briefs, engineering specs, and user research notes in Knowly AI.',
  avatarColor: '#4f46e5',
};

export const INITIAL_PREFERENCES = {
  theme: 'light', // 'light' | 'dark'
  compactMode: false,
  autoSaveChats: true,
  showDemoNotices: true,
  emailDigest: false,
};

export const INITIAL_DOCUMENTS = [
  {
    id: 'doc-1',
    name: 'Q4_Product_Roadmap_Brief.pdf',
    type: 'PDF',
    sizeBytes: 1843200,
    uploadedAt: '2026-11-28T10:15:00Z',
    pages: 14,
    category: 'Strategy',
    isSample: true,
    excerpt:
      '[Sample Demo Document Metadata] Placeholder preview for Q4 Product Roadmap Brief. Connect the backend ingestion pipeline to extract full PDF text and vector embeddings.',
    demoSummaries: {
      short:
        '[Frontend Demo Sample] Static placeholder summary for Q4_Product_Roadmap_Brief.pdf: Highlights planned Q4 milestones, onboarding UX upgrades, and knowledge retrieval latency targets. Live AI summarization will run after backend integration.',
      medium:
        '[Frontend Demo Sample] Static placeholder summary for Q4_Product_Roadmap_Brief.pdf:\n\n• Core Focus: Streamlining document ingestion for PDF, DOCX, and TXT sources.\n• Milestones: Beta release of workspace permissions and citation previews.\n• Metrics: Target sub-2s response framing once vector indexing is connected.\n\nNote: This is pre-populated demo text for UI preview only.',
      detailed:
        '[Frontend Demo Sample] Static placeholder summary for Q4_Product_Roadmap_Brief.pdf:\n\n1. Executive Overview\nOutlines the frontend-first architecture followed by API & vector store integration in subsequent phases.\n\n2. Key Deliverables\n• Unified document hub with drag-and-drop upload and metadata filtering.\n• Multi-turn Q&A workspace with document scope selection.\n• Configurable Short, Medium, and Detailed summary presets.\n\n3. Next Engineering Phase\nConnect document chunking, embeddings, and live LLM inference endpoints.\n\nNote: This is pre-populated demo text for UI preview only.',
    },
  },
  {
    id: 'doc-2',
    name: 'Customer_Discovery_Interviews.docx',
    type: 'DOCX',
    sizeBytes: 942080,
    uploadedAt: '2026-11-29T14:40:00Z',
    pages: 9,
    category: 'Research',
    isSample: true,
    excerpt:
      '[Sample Demo Document Metadata] Placeholder preview for Customer Discovery Interviews. Connect backend DOCX parsing to inspect live document chunks.',
    demoSummaries: {
      short:
        '[Frontend Demo Sample] Static placeholder summary for Customer_Discovery_Interviews.docx: Captures sample user feedback themes around faster document search and concise executive summaries.',
      medium:
        '[Frontend Demo Sample] Static placeholder summary for Customer_Discovery_Interviews.docx:\n\n• Top Request: Instant cross-document search with clear source references.\n• Workflow Pain Point: Manually reviewing long meeting notes before stakeholder reviews.\n• Desired Output: Toggleable summary lengths for quick vs. deep reading.\n\nNote: This is pre-populated demo text for UI preview only.',
      detailed:
        '[Frontend Demo Sample] Static placeholder summary for Customer_Discovery_Interviews.docx:\n\n1. Research Cohort\nSample placeholder entry representing 12 stakeholder interviews across product and operations teams.\n\n2. Recurring Themes\n• Knowledge silos across PDF reports and Word specifications.\n• Preference for clean, distraction-free reading and chat history retrieval.\n• Need for transparent AI source attribution.\n\nNote: This is pre-populated demo text for UI preview only.',
    },
  },
  {
    id: 'doc-3',
    name: 'API_Architecture_Notes.txt',
    type: 'TXT',
    sizeBytes: 64512,
    uploadedAt: '2026-11-30T09:05:00Z',
    pages: 4,
    category: 'Engineering',
    isSample: true,
    excerpt:
      'Knowly AI Step 1 Architecture Notes (Demo Text):\n- Frontend: React + Vite + React Router + Lucide Icons.\n- Supported UI upload formats: PDF, DOCX, TXT.\n- Step 2 (Planned): Backend upload API, text extraction, embeddings, and AI Q&A endpoints.',
    demoSummaries: {
      short:
        '[Frontend Demo Sample] Static placeholder summary for API_Architecture_Notes.txt: Documents the two-step build plan starting with the React/Vite frontend before connecting backend AI services.',
      medium:
        '[Frontend Demo Sample] Static placeholder summary for API_Architecture_Notes.txt:\n\n• Step 1: Complete interactive React + Vite frontend with demo state.\n• Supported Formats: PDF, DOCX, and TXT upload workflows.\n• Step 2: Planned backend integration for parsing, embeddings, and live AI responses.\n\nNote: This is pre-populated demo text for UI preview only.',
      detailed:
        '[Frontend Demo Sample] Static placeholder summary for API_Architecture_Notes.txt:\n\n1. Frontend Foundation\nBuilt with modular React components, React Router navigation, and a light/dark navy SaaS theme.\n\n2. Document Pipeline Plan\n• Client validates PDF/DOCX/TXT files and displays metadata.\n• Backend service (upcoming) will handle extraction, chunking, and semantic search.\n\n3. Transparency Principle\nFrontend demo state clearly distinguishes placeholder previews from live AI analysis.\n\nNote: This is pre-populated demo text for UI preview only.',
    },
  },
  {
    id: 'doc-4',
    name: 'Onboarding_Playbook_2026.pdf',
    type: 'PDF',
    sizeBytes: 2457600,
    uploadedAt: '2026-12-01T08:20:00Z',
    pages: 22,
    category: 'Operations',
    isSample: true,
    excerpt:
      '[Sample Demo Document Metadata] Placeholder preview for Onboarding Playbook 2026. Upload or connect backend storage to view extracted PDF sections.',
    demoSummaries: {
      short:
        '[Frontend Demo Sample] Static placeholder summary for Onboarding_Playbook_2026.pdf: Outlines 30-60-90 day onboarding checklists and team knowledge base conventions.',
      medium:
        '[Frontend Demo Sample] Static placeholder summary for Onboarding_Playbook_2026.pdf:\n\n• Week 1: Workspace setup, tool access, and core documentation review.\n• Month 1: Shadowing sessions and first project milestone.\n• Knowledge Hygiene: Tagging documents by category for faster retrieval.\n\nNote: This is pre-populated demo text for UI preview only.',
      detailed:
        '[Frontend Demo Sample] Static placeholder summary for Onboarding_Playbook_2026.pdf:\n\n1. Purpose\nStandardizes onboarding across engineering, design, and product hires.\n\n2. Phased Milestones\n• Days 1-30: Environment readiness and foundational reading.\n• Days 31-60: Guided feature delivery and peer reviews.\n• Days 61-90: Independent ownership and documentation updates.\n\nNote: This is pre-populated demo text for UI preview only.',
    },
  },
];

export const SUGGESTED_QUESTIONS = [
  'What is the planned architecture in API_Architecture_Notes.txt?',
  'Show how a multi-document answer layout will look in Knowly AI',
  'Summarize the key sections of Q4_Product_Roadmap_Brief.pdf',
  'How will citations appear once backend AI is connected?',
];

export const INITIAL_CONVERSATIONS = [
  {
    id: 'conv-1',
    title: 'Frontend Demo Walkthrough & Architecture',
    documentId: 'doc-3',
    documentName: 'API_Architecture_Notes.txt',
    updatedAt: '2026-12-01T09:30:00Z',
    starred: true,
    messages: [
      {
        id: 'msg-1',
        role: 'user',
        content: 'How is Knowly AI structured for Step 1?',
        timestamp: '2026-12-01T09:28:00Z',
      },
      {
        id: 'msg-2',
        role: 'assistant',
        isDemoPlaceholder: true,
        content:
          'This is a sample demo conversation illustrating the Knowly AI chat layout. In Step 1 (Frontend Only), no live backend or AI model is connected yet. Once Step 2 backend APIs are integrated, Knowly AI will search your indexed documents and generate grounded answers with real source citations.',
        timestamp: '2026-12-01T09:28:05Z',
      },
    ],
  },
  {
    id: 'conv-2',
    title: 'Q4 Roadmap UI Preview Discussion',
    documentId: 'doc-1',
    documentName: 'Q4_Product_Roadmap_Brief.pdf',
    updatedAt: '2026-11-30T16:15:00Z',
    starred: false,
    messages: [
      {
        id: 'msg-3',
        role: 'user',
        content: 'Can I scope questions to a specific uploaded document?',
        timestamp: '2026-11-30T16:14:00Z',
      },
      {
        id: 'msg-4',
        role: 'assistant',
        isDemoPlaceholder: true,
        content:
          'Yes! Use the document selector at the top of the AI Chat workspace to choose a specific file (such as Q4_Product_Roadmap_Brief.pdf) or query across all documents. Note: This message is frontend sample data — real document retrieval will run once the backend is connected.',
        timestamp: '2026-11-30T16:14:06Z',
      },
    ],
  },
  {
    id: 'conv-3',
    title: 'Customer Discovery Notes Layout Check',
    documentId: 'doc-2',
    documentName: 'Customer_Discovery_Interviews.docx',
    updatedAt: '2026-11-29T11:20:00Z',
    starred: true,
    messages: [
      {
        id: 'msg-5',
        role: 'user',
        content: 'Which file formats does the Knowly AI uploader support?',
        timestamp: '2026-11-29T11:19:00Z',
      },
      {
        id: 'msg-6',
        role: 'assistant',
        isDemoPlaceholder: true,
        content:
          'The My Documents page supports PDF, DOCX, and TXT uploads via drag-and-drop or the file browser. In this frontend-only build, file metadata (and plain text previews for TXT files) is stored locally in your browser session.',
        timestamp: '2026-11-29T11:19:04Z',
      },
    ],
  },
];

export const INITIAL_ACTIVITIES = [
  {
    id: 'act-1',
    type: 'upload',
    title: 'Sample document added: Onboarding_Playbook_2026.pdf',
    timestamp: '2026-12-01T08:20:00Z',
  },
  {
    id: 'act-2',
    type: 'chat',
    title: 'Viewed demo chat: Frontend Demo Walkthrough & Architecture',
    timestamp: '2026-12-01T09:30:00Z',
  },
  {
    id: 'act-3',
    type: 'summary',
    title: 'Demo summary previewed for API_Architecture_Notes.txt',
    timestamp: '2026-11-30T15:10:00Z',
  },
  {
    id: 'act-4',
    type: 'upload',
    title: 'Sample document added: Customer_Discovery_Interviews.docx',
    timestamp: '2026-11-29T14:40:00Z',
  },
];

export function formatFileSize(bytes) {
  if (!bytes || bytes === 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(1024));
  const val = bytes / Math.pow(1024, i);
  return `${val >= 10 || i === 0 ? val.toFixed(0) : val.toFixed(1)} ${units[i]}`;
}

export function formatRelativeDate(isoString) {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return 'Recently';
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function formatTime(isoString) {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
  });
}
