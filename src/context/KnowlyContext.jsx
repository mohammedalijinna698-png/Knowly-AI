import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  INITIAL_ACTIVITIES,
  INITIAL_CONVERSATIONS,
  INITIAL_DOCUMENTS,
  INITIAL_PREFERENCES,
  INITIAL_USER_PROFILE,
} from '../data/demoData';
import {
  askChatApi,
  clearConversationApi,
  compareDocumentsApi,
  createConversationApi,
  deleteConversationApi,
  deleteDocumentApi,
  editMessageApi,
  exportConversationApi,
  fetchDashboardOverviewApi,
  generateSummaryApi,
  getAiStatusApi,
  getConversationDetailApi,
  getDocumentAnalysisApi,
  listConversationsApi,
  listDocumentsApi,
  listModelCatalogApi,
  listPromptsApi,
  listSummariesApi,
  regenerateChatApi,
  searchDocumentsApi,
  streamChatApi,
  updateConversationApi,
  uploadDocumentApi,
  uploadDocumentsBatchApi,
} from '../services/knowlyApi';
import { useAuth } from './useAuth';
import { KnowlyContext } from './useKnowly';

const PREFS_STORAGE_KEY = 'knowly_ai_preferences_v2';

const DEFAULT_PROMPT_PRESETS = [
  {
    id: 'default_rag',
    name: 'Grounded Knowledge Assistant',
    description: 'Strict document-grounded assistant with explicit citations.',
    is_builtin: true,
    is_default: true,
  },
  {
    id: 'concise_executive',
    name: 'Concise Executive Brief',
    description: 'Crisp bullet takeaways and key insights.',
    is_builtin: true,
    is_default: false,
  },
  {
    id: 'deep_analyst',
    name: 'Deep Technical Analyst',
    description: 'Methodical breakdown with supporting evidence.',
    is_builtin: true,
    is_default: false,
  },
  {
    id: 'study_tutor',
    name: 'Interactive Study Tutor',
    description: 'Clear explanations and definitions for study.',
    is_builtin: true,
    is_default: false,
  },
  {
    id: 'code_architect',
    name: 'Engineering & Code Advisor',
    description: 'Structured architecture & formatted code examples.',
    is_builtin: true,
    is_default: false,
  },
];

const DEFAULT_MODEL_OPTIONS = [
  { id: 'openai:gpt-4o-mini', provider: 'openai', model: 'gpt-4o-mini', label: 'GPT-4o Mini' },
  { id: 'openai:gpt-4o', provider: 'openai', model: 'gpt-4o', label: 'GPT-4o' },
  { id: 'gemini:gemini-2.5-flash', provider: 'gemini', model: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash' },
  { id: 'ollama:llama3.2', provider: 'ollama', model: 'llama3.2', label: 'Llama 3.2 (Local)' },
];

const CHAT_CATEGORIES = ['General', 'Q&A', 'Research', 'Coding', 'Writing', 'Study'];

function buildMinimalPdfBlob(linesText) {
  const rawLines = String(linesText || '').split(/\r?\n/);
  const wrapped = [];
  for (const line of rawLines) {
    if (!line.trim()) {
      wrapped.push('');
      continue;
    }
    for (let i = 0; i < line.length; i += 88) {
      wrapped.push(line.slice(i, i + 88));
    }
  }
  const pageLines = wrapped.slice(0, 48);
  const esc = (str) =>
    str.replace(/[^\x20-\x7E]/g, '?').replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)');
  const cmds = ['BT', '/F1 10 Tf', '14 TL', '48 752 Td'];
  pageLines.forEach((line, idx) => {
    cmds.push(`${idx === 0 ? '' : 'T* '}(${esc(line)}) Tj`);
  });
  cmds.push('ET');
  const stream = cmds.join('\n');
  const objs = [
    '1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n',
    '2 0 obj\n<< /Type /Pages /Kids [4 0 R] /Count 1 >>\nendobj\n',
    '3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n',
    '4 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>\nendobj\n',
    `5 0 obj\n<< /Length ${stream.length} >>\nstream\n${stream}\nendstream\nendobj\n`,
  ];
  let pdf = '%PDF-1.4\n';
  const offsets = [0];
  for (const obj of objs) {
    offsets.push(pdf.length);
    pdf += obj;
  }
  const xrefPos = pdf.length;
  pdf += `xref\n0 ${offsets.length}\n0000000000 65535 f \n`;
  for (let i = 1; i < offsets.length; i += 1) {
    pdf += `${String(offsets[i]).padStart(10, '0')} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF\n`;
  return new Blob([pdf], { type: 'application/pdf' });
}

function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function loadStoredPreferences() {
  try {
    const raw = localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) return null;
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function mapDocumentFromApi(doc) {
  const statusLabel = doc.processing_status || 'completed';
  const pagesText = doc.page_count ? `${doc.page_count} page(s)` : 'Processed';
  const wordsText = doc.word_count ? `${doc.word_count} words` : '0 words';
  const excerpt = doc.processing_error
    ? `Processing issue: ${doc.processing_error}`
    : `${doc.file_type} document • ${pagesText} • ${wordsText} • ${doc.chunk_count || 0} indexed chunks • Status: ${statusLabel}`;

  return {
    id: doc.id,
    name: doc.original_filename,
    type: doc.file_type,
    sizeBytes: doc.size_bytes,
    uploadedAt: doc.uploaded_at,
    category: doc.category || 'Uploaded',
    pageCount: doc.page_count,
    wordCount: doc.word_count || 0,
    chunkCount: doc.chunk_count || 0,
    processingStatus: statusLabel,
    processingError: doc.processing_error,
    excerpt,
  };
}

function mapConversationFromApi(conv) {
  return {
    id: conv.id,
    title: conv.title,
    documentId: conv.document_id || 'all',
    documentName: conv.document_name || 'All Documents',
    updatedAt: conv.updated_at,
    starred: Boolean(conv.starred),
    pinned: Boolean(conv.pinned),
    folder: conv.folder || '',
    category: conv.category || 'General',
    messageCount: conv.message_count ?? 0,
    lastMessagePreview: conv.last_message_preview || null,
    messages: [],
    messagesLoaded: false,
  };
}

function mapActivityFromApi(act) {
  return {
    id: act.id,
    type: act.action_type,
    title: act.title,
    timestamp: act.created_at,
  };
}

export function KnowlyProvider({ children }) {
  const {
    user: authUser,
    token,
    isDemoMode,
    updateProfile: updateAuthProfile,
    handleSessionExpired,
  } = useAuth();
  const storedPrefs = useMemo(() => loadStoredPreferences(), []);

  const [documents, setDocuments] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [activities, setActivities] = useState([]);
  const [dashboardCounts, setDashboardCounts] = useState({
    totalDocuments: 0,
    questionsAsked: 0,
    summariesGenerated: 0,
    storageUsedBytes: 0,
  });
  const [aiStatus, setAiStatus] = useState(null);
  const [availableModels, setAvailableModels] = useState(DEFAULT_MODEL_OPTIONS);
  const [promptPresets, setPromptPresets] = useState(DEFAULT_PROMPT_PRESETS);
  const [isLoadingWorkspace, setIsLoadingWorkspace] = useState(false);

  const [userProfile, setUserProfile] = useState(
    () => storedPrefs?.userProfile || INITIAL_USER_PROFILE
  );
  const [preferences, setPreferences] = useState(
    () => storedPrefs?.preferences || INITIAL_PREFERENCES
  );
  const [toasts, setToasts] = useState([]);

  const effectiveUserProfile = useMemo(() => {
    if (!authUser) return userProfile;
    return {
      ...userProfile,
      name: authUser.full_name,
      email: authUser.email,
      role: authUser.role || userProfile.role,
    };
  }, [authUser, userProfile]);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', preferences.theme);
  }, [preferences.theme]);

  useEffect(() => {
    try {
      localStorage.setItem(
        PREFS_STORAGE_KEY,
        JSON.stringify({
          userProfile: effectiveUserProfile,
          preferences,
        })
      );
    } catch {
      // Ignore storage quota errors
    }
  }, [effectiveUserProfile, preferences]);

  const showToast = useCallback((message, variant = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev, { id, message, variant }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 3400);
  }, []);

  const onUnauthorized = useCallback(
    (detail) => {
      handleSessionExpired(detail);
    },
    [handleSessionExpired]
  );

  const refreshWorkspace = useCallback(async () => {
    if (!token || !authUser) {
      setDocuments([]);
      setConversations([]);
      setActivities([]);
      setActiveConversationId(null);
      setDashboardCounts({
        totalDocuments: 0,
        questionsAsked: 0,
        summariesGenerated: 0,
        storageUsedBytes: 0,
      });
      return;
    }

    if (isDemoMode) {
      const demoDocs = INITIAL_DOCUMENTS.map((doc) => ({
        ...doc,
        pageCount: doc.pages || 4,
        wordCount: 450,
        chunkCount: 6,
        processingStatus: 'completed',
      }));
      const demoConvs = INITIAL_CONVERSATIONS.map((conv, idx) => ({
        ...conv,
        pinned: idx === 0,
        folder: idx === 0 ? 'Architecture' : idx === 1 ? 'Product' : 'Research',
        category: idx === 0 ? 'Coding' : idx === 1 ? 'Q&A' : 'Research',
        messageCount: conv.messages?.length || 0,
        lastMessagePreview:
          conv.messages?.[conv.messages.length - 1]?.content || null,
        messagesLoaded: true,
      }));
      const demoQuestions = demoConvs.reduce(
        (sum, conv) =>
          sum + (conv.messages || []).filter((m) => m.role === 'user').length,
        0
      );
      const demoStorage = demoDocs.reduce(
        (sum, doc) => sum + (doc.sizeBytes || 0),
        0
      );

      setDocuments((prev) => (prev.length > 0 ? prev : demoDocs));
      setConversations((prev) => (prev.length > 0 ? prev : demoConvs));
      setActivities((prev) => (prev.length > 0 ? prev : INITIAL_ACTIVITIES));
      setAvailableModels(DEFAULT_MODEL_OPTIONS);
      setPromptPresets(DEFAULT_PROMPT_PRESETS);
      setAiStatus({
        llm_provider: 'demo-local',
        llm_model: 'User Support Demo Mode',
        llm_configured: true,
        embedding_provider: 'demo-local',
        embedding_model: 'keyword-local',
        embedding_configured: true,
      });
      setDashboardCounts((prev) =>
        prev.totalDocuments > 0
          ? prev
          : {
              totalDocuments: demoDocs.length,
              questionsAsked: demoQuestions,
              summariesGenerated: 1,
              storageUsedBytes: demoStorage,
            }
      );
      setActiveConversationId((prev) => prev || demoConvs[0]?.id || null);
      return;
    }

    setIsLoadingWorkspace(true);
    try {
      const [docsRes, overviewRes, convsRes, statusRes, modelsRes, promptsRes] = await Promise.all([
        listDocumentsApi(token, {}, onUnauthorized),
        fetchDashboardOverviewApi(token, onUnauthorized),
        listConversationsApi(token, {}, onUnauthorized),
        getAiStatusApi(token, onUnauthorized).catch(() => null),
        listModelCatalogApi(token, onUnauthorized).catch(() => null),
        listPromptsApi(token, onUnauthorized).catch(() => null),
      ]);

      const mappedDocs = (docsRes.documents || []).map(mapDocumentFromApi);
      const mappedConvs = (convsRes.conversations || []).map(mapConversationFromApi);
      const mappedActs = (overviewRes.recent_activity || []).map(mapActivityFromApi);
      if (modelsRes?.models?.length > 0) {
        setAvailableModels(modelsRes.models);
      }
      if (promptsRes?.prompts?.length > 0) {
        setPromptPresets(promptsRes.prompts);
      }

      setDocuments(mappedDocs);
      setConversations((prev) => {
        const prevById = new Map(prev.map((c) => [c.id, c]));
        const drafts = prev.filter((c) => String(c.id).startsWith('conv-draft-'));
        const merged = mappedConvs.map((fresh) => {
          const existing = prevById.get(fresh.id);
          if (
            existing &&
            existing.messagesLoaded &&
            existing.messageCount === fresh.messageCount
          ) {
            return {
              ...fresh,
              messages: existing.messages,
              messagesLoaded: true,
            };
          }
          return fresh;
        });
        return [...drafts, ...merged];
      });
      setActivities(mappedActs);
      if (statusRes) {
        setAiStatus(statusRes);
      }
      setDashboardCounts({
        totalDocuments: overviewRes.total_documents ?? mappedDocs.length,
        questionsAsked: overviewRes.questions_asked ?? 0,
        summariesGenerated: overviewRes.summaries_generated ?? 0,
        storageUsedBytes: overviewRes.storage_used_bytes ?? 0,
      });
      setActiveConversationId((prev) => {
        if (prev && String(prev).startsWith('conv-draft-')) return prev;
        if (prev && mappedConvs.some((c) => c.id === prev)) return prev;
        return mappedConvs[0]?.id || null;
      });
    } catch (err) {
      if (err?.status !== 401) {
        showToast(err?.message || 'Unable to load workspace data from backend.', 'error');
      }
    } finally {
      setIsLoadingWorkspace(false);
    }
  }, [token, authUser, isDemoMode, onUnauthorized, showToast]);

  useEffect(() => {
    let active = true;
    const timerId = window.setTimeout(() => {
      if (active) {
        refreshWorkspace();
      }
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timerId);
    };
  }, [refreshWorkspace]);

  const uploadDocuments = async (files, category = 'Uploaded') => {
    if (!token) return [];
    if (isDemoMode) {
      const added = [];
      for (const file of files) {
        const ext = (file.name.split('.').pop() || 'TXT').toUpperCase();
        let excerpt = `Local demo preview for "${file.name}". Upload in connected backend mode to run full vector indexing.`;
        if (['TXT', 'CSV'].includes(ext) && typeof file.text === 'function') {
          try {
            const text = await file.text();
            if (text.trim()) excerpt = text.trim().slice(0, 600);
          } catch {
            // Keep default preview
          }
        }
        const normalizedExt = ext === 'XLSM' ? 'XLSX' : ext;
        added.push({
          id: `doc-local-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          name: file.name,
          type: ['PDF', 'DOCX', 'XLSX', 'CSV', 'TXT'].includes(normalizedExt) ? normalizedExt : 'TXT',
          sizeBytes: file.size || 0,
          uploadedAt: new Date().toISOString(),
          category,
          pageCount: 1,
          wordCount: excerpt.split(/\s+/).filter(Boolean).length,
          chunkCount: 1,
          processingStatus: 'completed',
          excerpt,
        });
      }
      if (added.length > 0) {
        setDocuments((prev) => [...added, ...prev]);
        setDashboardCounts((prev) => ({
          ...prev,
          totalDocuments: prev.totalDocuments + added.length,
          storageUsedBytes:
            prev.storageUsedBytes +
            added.reduce((acc, d) => acc + (d.sizeBytes || 0), 0),
        }));
        setActivities((prev) => [
          {
            id: `act-${Date.now()}`,
            type: 'upload',
            title: `Uploaded "${added[0].name}"`,
            timestamp: new Date().toISOString(),
          },
          ...prev,
        ]);
        showToast(
          added.length === 1
            ? `Uploaded "${added[0].name}"`
            : `Uploaded ${added.length} documents`
        );
      }
      return added;
    }
    let uploaded = [];

    if (files.length > 1) {
      try {
        const batchRes = await uploadDocumentsBatchApi(token, files, category, onUnauthorized);
        uploaded = (batchRes.uploaded || []).map(mapDocumentFromApi);
        for (const errItem of batchRes.failed || []) {
          showToast(`Failed to upload "${errItem.filename}": ${errItem.detail}`, 'error');
        }
      } catch (err) {
        showToast(err?.message || 'Batch upload failed.', 'error');
      }
    } else {
      for (const file of files) {
        try {
          const res = await uploadDocumentApi(token, file, category, onUnauthorized);
          uploaded.push(mapDocumentFromApi(res));
        } catch (err) {
          showToast(
            `Failed to upload "${file.name}": ${err?.message || 'Upload error'}`,
            'error'
          );
        }
      }
    }

    if (uploaded.length > 0) {
      setDocuments((prev) => [...uploaded, ...prev]);
      showToast(
        uploaded.length === 1
          ? `Uploaded "${uploaded[0].name}" to Knowly AI`
          : `Uploaded ${uploaded.length} documents to Knowly AI`
      );
      await refreshWorkspace();
    }
    return uploaded;
  };

  const getDocumentAnalysis = useCallback(
    async (documentId) => {
      if (!token || !documentId) return null;
      if (isDemoMode || String(documentId).startsWith('doc-')) {
        const doc = documents.find((d) => d.id === documentId);
        if (!doc) return null;
        const words = (doc.excerpt || '').toLowerCase().match(/[a-z][a-z0-9_-]{3,}/g) || [];
        const uniqueWords = Array.from(new Set(words)).slice(0, 8);
        return {
          document_id: doc.id,
          filename: doc.name,
          file_type: doc.type,
          category: doc.category || 'Workspace',
          size_bytes: doc.sizeBytes || 0,
          page_count: doc.pageCount || doc.pages || 1,
          word_count: doc.wordCount || 350,
          chunk_count: doc.chunkCount || 4,
          estimated_tokens: Math.max(40, Math.round((doc.wordCount || 350) * 1.3)),
          sections: [`${doc.type === 'XLSX' ? 'Sheet 1' : 'Section 1'}: ${doc.name}`],
          top_keywords: uniqueWords,
          preview_snippets: [],
        };
      }
      return getDocumentAnalysisApi(token, documentId, onUnauthorized);
    },
    [token, isDemoMode, documents, onUnauthorized]
  );

  const compareDocuments = useCallback(
    async (documentIds, focus = '') => {
      if (!token || !Array.isArray(documentIds) || documentIds.length < 2) {
        throw new Error('Select at least 2 documents to compare.');
      }
      if (isDemoMode) {
        const selectedDocs = documents.filter((d) => documentIds.includes(d.id));
        const similarities = [
          `Compared ${selectedDocs.length} documents (${selectedDocs.map((d) => d.type).join(', ')}) in your Knowly AI workspace.`,
          'All selected documents are indexed for Q&A, keyword search, and source citations.',
        ];
        const differences = selectedDocs.map(
          (d) =>
            `${d.name} (${d.type}, ${d.category || 'Workspace'}): ${d.excerpt?.slice(0, 140) || 'Uploaded document'}`
        );
        return {
          documents: selectedDocs,
          comparison_summary: `Side-by-side comparison across ${selectedDocs.map((d) => d.name).join(' vs. ')}${focus ? ` (Focus: ${focus})` : ''}.`,
          similarities,
          differences,
          key_insights: selectedDocs.map((d) => d.demoSummaries?.short || d.excerpt || d.name),
          citations: selectedDocs.map((d, idx) => ({
            document_id: d.id,
            document_name: d.name,
            page_number: idx + 1,
            section_title: d.category || 'Overview',
            chunk_id: `cmp-${d.id}`,
            snippet: (d.excerpt || d.name).slice(0, 180),
            score: 1.0,
          })),
          model_used: 'demo-compare',
          fallback_used: true,
        };
      }
      const res = await compareDocumentsApi(token, { documentIds, focus }, onUnauthorized);
      return {
        ...res,
        documents: (res.documents || []).map(mapDocumentFromApi),
      };
    },
    [token, isDemoMode, documents, onUnauthorized]
  );

  const addDocuments = (newDocs) => {
    setDocuments((prev) => [...newDocs, ...prev]);
  };

  const deleteDocument = async (docId) => {
    if (!token) return;
    const target = documents.find((d) => d.id === docId);
    if (isDemoMode) {
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
      setDashboardCounts((prev) => ({
        ...prev,
        totalDocuments: Math.max(0, prev.totalDocuments - 1),
        storageUsedBytes: Math.max(0, prev.storageUsedBytes - (target?.sizeBytes || 0)),
      }));
      if (target) showToast(`Removed "${target.name}"`);
      return;
    }
    try {
      await deleteDocumentApi(token, docId, onUnauthorized);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
      await refreshWorkspace();
      if (target) {
        showToast(`Removed "${target.name}"`);
      }
    } catch (err) {
      showToast(err?.message || 'Failed to delete document.', 'error');
    }
  };

  const createConversation = (documentId = 'all', { folder = '', category = 'General', pinned = false } = {}) => {
    const doc = documents.find((d) => d.id === documentId);
    const draftId = `conv-draft-${Date.now()}`;
    const draft = {
      id: draftId,
      title: doc ? `Chat: ${doc.name}` : 'New Knowledge Chat',
      documentId: doc ? doc.id : 'all',
      documentName: doc ? doc.name : 'All Documents',
      updatedAt: new Date().toISOString(),
      starred: false,
      pinned: Boolean(pinned),
      folder,
      category,
      messageCount: 0,
      lastMessagePreview: null,
      messages: [],
      messagesLoaded: true,
    };

    setConversations((prev) => [
      draft,
      ...prev,
    ]);
    setActiveConversationId(draftId);
    return draftId;
  };

  const createPersistedConversation = async (documentId = 'all', options = {}) => {
    if (!token || isDemoMode) {
      return createConversation(documentId, options);
    }

    try {
      const response = await createConversationApi(
        token,
        { documentId, ...options },
        onUnauthorized
      );
      const conversation = {
        ...mapConversationFromApi(response),
        messagesLoaded: true,
      };
      setConversations((prev) => [conversation, ...prev]);
      setActiveConversationId(conversation.id);
      return conversation.id;
    } catch (err) {
      if (err?.status !== 401) {
        showToast(err?.message || 'Unable to create a new conversation.', 'error');
      }
      return null;
    }
  };

  const loadConversationDetail = useCallback(
    async (conversationId) => {
      if (
        !token ||
        isDemoMode ||
        !conversationId ||
        String(conversationId).startsWith('conv-temp-') ||
        String(conversationId).startsWith('conv-draft-')
      ) {
        return;
      }
      try {
        const detail = await getConversationDetailApi(
          token,
          conversationId,
          onUnauthorized
        );
        const mappedMsgs = (detail.messages || []).map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          sources: m.sources || [],
          modelUsed: m.model_used || null,
          editedAt: m.edited_at || null,
          timestamp: m.created_at,
        }));
        setConversations((prev) =>
          prev.map((c) =>
            c.id === conversationId
              ? {
                  ...c,
                  title: detail.title,
                  documentId: detail.document_id || 'all',
                  documentName: detail.document_name || 'All Documents',
                  starred: Boolean(detail.starred),
                  pinned: Boolean(detail.pinned),
                  folder: detail.folder || '',
                  category: detail.category || 'General',
                  messages: mappedMsgs,
                  messageCount: mappedMsgs.length,
                  messagesLoaded: true,
                }
              : c
          )
        );
      } catch (err) {
        if (err?.status !== 401) {
          showToast(err?.message || 'Unable to load conversation messages.', 'error');
        }
      }
    },
    [token, isDemoMode, onUnauthorized, showToast]
  );

  const buildDemoAssistantMessage = (promptText, scopedDoc, modelLabel = 'User Support Demo Mode') => {
    const lower = promptText.toLowerCase();
    const candidates = scopedDoc ? [scopedDoc] : documents;
    const matchedDoc =
      candidates.find((d) => {
        const haystack = `${d.name} ${d.category} ${d.excerpt || ''}`.toLowerCase();
        return lower
          .split(/\s+/)
          .filter((w) => w.length > 2)
          .some((word) => haystack.includes(word));
      }) || candidates[0];

    const summarySnippet = matchedDoc
      ? matchedDoc.demoSummaries?.short || matchedDoc.excerpt || 'Indexed document preview.'
      : 'No documents uploaded yet. Upload a PDF, DOCX, or TXT file in My Documents to explore it here.';

    return {
      id: `msg-${Date.now()}-a`,
      role: 'assistant',
      content: matchedDoc
        ? `Here is what I found in "${matchedDoc.name}" regarding "${promptText}":\n\n${summarySnippet}`
        : `User Support Demo Mode received: "${promptText}". ${summarySnippet}`,
      sources: matchedDoc
        ? [
            {
              document_id: matchedDoc.id,
              document_name: matchedDoc.name,
              page_number: 1,
              snippet: summarySnippet.slice(0, 180),
            },
          ]
        : [],
      modelUsed: modelLabel,
      timestamp: new Date().toISOString(),
    };
  };

  const sendMessage = async (
    conversationId,
    text,
    documentId = 'all',
    options = {}
  ) => {
    const trimmed = text.trim();
    if (!trimmed) return null;

    const {
      provider,
      model,
      promptId,
      stream = true,
      temporary = false,
      temporaryHistory = [],
      onTemporaryUpdate,
      signal,
    } = options;

    const now = new Date().toISOString();
    const scopedDoc = documents.find((d) => d.id === documentId);
    const scopeLabel = scopedDoc ? scopedDoc.name : 'All Documents';
    const tempUserId = `msg-${Date.now()}-u`;
    const tempStreamId = `msg-${Date.now()}-stream`;

    const optimisticUserMsg = {
      id: tempUserId,
      role: 'user',
      content: trimmed,
      sources: [],
      timestamp: now,
    };

    if (temporary) {
      if (isDemoMode || !token) {
        const demoReply = buildDemoAssistantMessage(
          trimmed,
          scopedDoc,
          model ? `${provider || 'demo'}:${model}` : 'User Support Demo Mode'
        );
        if (typeof onTemporaryUpdate === 'function') {
          onTemporaryUpdate({
            userMessage: optimisticUserMsg,
            assistantMessage: demoReply,
          });
        }
        return { userMessage: optimisticUserMsg, assistantMessage: demoReply };
      }

      try {
        let streamedText = '';
        let streamedSources = [];
        let finalDone = null;
        await streamChatApi(
          token,
          {
            question: trimmed,
            documentId,
            provider,
            model,
            promptId,
            temporary: true,
            temporaryHistory,
          },
          {
            signal,
            onMeta: (meta) => {
              streamedSources = meta.sources || [];
              if (typeof onTemporaryUpdate === 'function') {
                onTemporaryUpdate({
                  userMessage: optimisticUserMsg,
                  assistantMessage: {
                    id: tempStreamId,
                    role: 'assistant',
                    content: '',
                    sources: streamedSources,
                    modelUsed: meta.model,
                    isStreaming: true,
                    timestamp: new Date().toISOString(),
                  },
                });
              }
            },
            onDelta: (delta) => {
              streamedText += delta.delta || '';
              if (typeof onTemporaryUpdate === 'function') {
                onTemporaryUpdate({
                  userMessage: optimisticUserMsg,
                  assistantMessage: {
                    id: tempStreamId,
                    role: 'assistant',
                    content: streamedText,
                    sources: streamedSources,
                    modelUsed: delta.model,
                    isStreaming: true,
                    timestamp: new Date().toISOString(),
                  },
                });
              }
            },
            onDone: (done) => {
              finalDone = done;
            },
          }
        );
        if (finalDone?.assistant_message) {
          const finalPair = {
            userMessage: {
              id: finalDone.user_message.id,
              role: 'user',
              content: finalDone.user_message.content,
              sources: [],
              timestamp: finalDone.user_message.created_at,
            },
            assistantMessage: {
              id: finalDone.assistant_message.id,
              role: 'assistant',
              content: finalDone.assistant_message.content,
              sources: finalDone.assistant_message.sources || [],
              modelUsed: finalDone.assistant_message.model_used,
              timestamp: finalDone.assistant_message.created_at,
            },
          };
          if (typeof onTemporaryUpdate === 'function') {
            onTemporaryUpdate(finalPair);
          }
          return finalPair;
        }
      } catch (err) {
        if (err?.name === 'AbortError') return null;
        try {
          const res = await askChatApi(
            token,
            {
              question: trimmed,
              documentId,
              provider,
              model,
              promptId,
              temporary: true,
              temporaryHistory,
              allowExtractiveFallback: true,
            },
            onUnauthorized
          );
          const pair = {
            userMessage: {
              id: res.user_message.id,
              role: 'user',
              content: res.user_message.content,
              sources: [],
              timestamp: res.user_message.created_at,
            },
            assistantMessage: {
              id: res.assistant_message.id,
              role: 'assistant',
              content: res.assistant_message.content,
              sources: res.assistant_message.sources || [],
              modelUsed: res.assistant_message.model_used,
              timestamp: res.assistant_message.created_at,
            },
          };
          if (typeof onTemporaryUpdate === 'function') onTemporaryUpdate(pair);
          return pair;
        } catch (innerErr) {
          showToast(innerErr?.message || 'Unable to reply in Temporary Chat.', 'error');
        }
      }
      return null;
    }

    setConversations((prev) => {
      const exists = prev.some((c) => c.id === conversationId);
      if (!exists) {
        return [
          {
            id: conversationId,
            title: trimmed.length > 44 ? `${trimmed.slice(0, 44)}...` : trimmed,
            documentId: scopedDoc ? scopedDoc.id : 'all',
            documentName: scopeLabel,
            updatedAt: now,
            starred: false,
            pinned: false,
            folder: '',
            category: 'General',
            messageCount: 1,
            messages: [optimisticUserMsg],
            messagesLoaded: true,
          },
          ...prev,
        ];
      }

      return prev.map((conv) => {
        if (conv.id !== conversationId) return conv;
        const isFirstUserTurn = conv.messages.length === 0;
        const nextMessages = [...conv.messages, optimisticUserMsg];
        return {
          ...conv,
          title: isFirstUserTurn
            ? trimmed.length > 44
              ? `${trimmed.slice(0, 44)}...`
              : trimmed
            : conv.title,
          documentId: scopedDoc ? scopedDoc.id : 'all',
          documentName: scopeLabel,
          updatedAt: now,
          messageCount: nextMessages.length,
          messages: nextMessages,
        };
      });
    });

    if (!token) return null;

    if (isDemoMode) {
      const demoReply = buildDemoAssistantMessage(
        trimmed,
        scopedDoc,
        model ? `${provider || 'demo'}:${model}` : 'User Support Demo Mode'
      );
      setConversations((prev) =>
        prev.map((conv) => {
          if (conv.id !== conversationId) return conv;
          const nextMessages = [...conv.messages, demoReply];
          return {
            ...conv,
            updatedAt: demoReply.timestamp,
            messageCount: nextMessages.length,
            lastMessagePreview: demoReply.content,
            messages: nextMessages,
            messagesLoaded: true,
          };
        })
      );
      setDashboardCounts((prev) => ({
        ...prev,
        questionsAsked: prev.questionsAsked + 1,
      }));
      setActivities((prev) => [
        {
          id: `act-${Date.now()}`,
          type: 'chat',
          title: `Asked AI: ${trimmed.slice(0, 60)}`,
          timestamp: demoReply.timestamp,
        },
        ...prev,
      ]);
      return demoReply;
    }

    const applyFinalResponse = (res) => {
      const persistedUser = {
        id: res.user_message.id,
        role: res.user_message.role,
        content: res.user_message.content,
        sources: res.user_message.sources || [],
        editedAt: res.user_message.edited_at || null,
        timestamp: res.user_message.created_at,
      };
      const persistedAssistant = {
        id: res.assistant_message.id,
        role: res.assistant_message.role,
        content: res.assistant_message.content,
        sources: res.assistant_message.sources || [],
        modelUsed: res.assistant_message.model_used,
        timestamp: res.assistant_message.created_at,
      };

      setConversations((prev) =>
        prev.map((conv) => {
          if (conv.id !== conversationId && conv.id !== res.conversation_id) {
            return conv;
          }
          const withoutTemp = conv.messages.filter(
            (m) => m.id !== tempUserId && m.id !== tempStreamId
          );
          const nextMessages = [...withoutTemp, persistedUser, persistedAssistant];
          return {
            ...conv,
            id: res.conversation_id,
            title: res.conversation_title || conv.title,
            documentId: res.document_id || 'all',
            updatedAt: persistedAssistant.timestamp,
            messageCount: nextMessages.length,
            lastMessagePreview: persistedAssistant.content,
            messages: nextMessages,
            messagesLoaded: true,
          };
        })
      );
      setActiveConversationId((prev) =>
        prev === conversationId ? res.conversation_id : prev
      );
      refreshWorkspace();
    };

    try {
      if (stream) {
        let streamedText = '';
        let streamedSources = [];
        let streamConvId = conversationId;
        let doneData = null;

        await streamChatApi(
          token,
          {
            question: trimmed,
            conversationId,
            documentId,
            provider,
            model,
            promptId,
          },
          {
            signal,
            onUnauthorized,
            onMeta: (meta) => {
              streamedSources = meta.sources || [];
              if (meta.conversation_id) {
                streamConvId = meta.conversation_id;
              }
              setConversations((prev) =>
                prev.map((conv) => {
                  if (conv.id !== conversationId && conv.id !== streamConvId) {
                    return conv;
                  }
                  const hasPlaceholder = conv.messages.some((m) => m.id === tempStreamId);
                  if (hasPlaceholder) return conv;
                  return {
                    ...conv,
                    id: streamConvId,
                    messages: [
                      ...conv.messages,
                      {
                        id: tempStreamId,
                        role: 'assistant',
                        content: '',
                        sources: streamedSources,
                        modelUsed: meta.model,
                        isStreaming: true,
                        timestamp: new Date().toISOString(),
                      },
                    ],
                  };
                })
              );
              if (streamConvId !== conversationId) {
                setActiveConversationId((prev) =>
                  prev === conversationId ? streamConvId : prev
                );
              }
            },
            onDelta: (delta) => {
              streamedText += delta.delta || '';
              setConversations((prev) =>
                prev.map((conv) => {
                  if (conv.id !== conversationId && conv.id !== streamConvId) {
                    return conv;
                  }
                  return {
                    ...conv,
                    messages: conv.messages.map((m) =>
                      m.id === tempStreamId
                        ? { ...m, content: streamedText, modelUsed: delta.model || m.modelUsed }
                        : m
                    ),
                  };
                })
              );
            },
            onDone: (done) => {
              doneData = done;
            },
          }
        );

        if (doneData) {
          applyFinalResponse(doneData);
          return doneData;
        }
      }

      const res = await askChatApi(
        token,
        {
          question: trimmed,
          conversationId,
          documentId,
          provider,
          model,
          promptId,
        },
        onUnauthorized
      );
      applyFinalResponse(res);
      return res;
    } catch (err) {
      if (err?.name === 'AbortError') {
        setConversations((prev) =>
          prev.map((conv) =>
            conv.id === conversationId
              ? {
                  ...conv,
                  messages: conv.messages.map((m) =>
                    m.id === tempStreamId ? { ...m, isStreaming: false } : m
                  ),
                }
              : conv
          )
        );
        return null;
      }
      const errMsg = err?.message || 'Unable to generate AI response.';
      showToast(errMsg, 'error');
      const errorNotice = {
        id: `msg-${Date.now()}-err`,
        role: 'assistant',
        isErrorNotice: true,
        content: errMsg,
        sources: [],
        timestamp: new Date().toISOString(),
      };
      setConversations((prev) =>
        prev.map((conv) =>
          conv.id === conversationId
            ? {
                ...conv,
                messages: [
                  ...conv.messages.filter((m) => m.id !== tempStreamId),
                  errorNotice,
                ],
                messageCount: conv.messages.length + 1,
              }
            : conv
        )
      );
      return null;
    }
  };

  const updateConversationScope = async (conversationId, documentId) => {
    const doc = documents.find((d) => d.id === documentId);
    setConversations((prev) =>
      prev.map((c) =>
        c.id === conversationId
          ? {
              ...c,
              documentId: doc ? doc.id : 'all',
              documentName: doc ? doc.name : 'All Documents',
            }
          : c
      )
    );
    if (
      token &&
      !isDemoMode &&
      !String(conversationId).startsWith('conv-temp-') &&
      !String(conversationId).startsWith('conv-draft-')
    ) {
      try {
        await updateConversationApi(
          token,
          conversationId,
          { document_id: doc ? doc.id : null },
          onUnauthorized
        );
      } catch {
        // Ignore transient scope update errors
      }
    }
  };

  const renameConversation = async (conversationId, nextTitle) => {
    const cleaned = nextTitle.trim();
    if (!cleaned) return;
    setConversations((prev) =>
      prev.map((c) => (c.id === conversationId ? { ...c, title: cleaned } : c))
    );
    if (
      token &&
      !isDemoMode &&
      !String(conversationId).startsWith('conv-temp-') &&
      !String(conversationId).startsWith('conv-draft-')
    ) {
      try {
        await updateConversationApi(
          token,
          conversationId,
          { title: cleaned },
          onUnauthorized
        );
        showToast('Conversation renamed');
      } catch (err) {
        showToast(err?.message || 'Failed to rename conversation.', 'error');
      }
    } else {
      showToast('Conversation renamed');
    }
  };

  const toggleStarConversation = async (conversationId) => {
    const target = conversations.find((c) => c.id === conversationId);
    if (!target) return;
    const nextStarred = !target.starred;

    setConversations((prev) =>
      prev.map((c) =>
        c.id === conversationId ? { ...c, starred: nextStarred } : c
      )
    );

    if (
      token &&
      !isDemoMode &&
      !String(conversationId).startsWith('conv-temp-') &&
      !String(conversationId).startsWith('conv-draft-')
    ) {
      try {
        await updateConversationApi(
          token,
          conversationId,
          { starred: nextStarred },
          onUnauthorized
        );
      } catch (err) {
        showToast(err?.message || 'Failed to update conversation.', 'error');
      }
    }
  };

  const togglePinConversation = async (conversationId) => {
    const target = conversations.find((c) => c.id === conversationId);
    if (!target) return;
    const nextPinned = !target.pinned;

    setConversations((prev) => {
      const updated = prev.map((c) =>
        c.id === conversationId ? { ...c, pinned: nextPinned } : c
      );
      return [...updated].sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));
    });

    if (
      token &&
      !isDemoMode &&
      !String(conversationId).startsWith('conv-temp-') &&
      !String(conversationId).startsWith('conv-draft-')
    ) {
      try {
        await updateConversationApi(
          token,
          conversationId,
          { pinned: nextPinned },
          onUnauthorized
        );
      } catch (err) {
        showToast(err?.message || 'Failed to update pin status.', 'error');
      }
    }
  };

  const updateConversationMeta = async (conversationId, { folder, category } = {}) => {
    setConversations((prev) =>
      prev.map((c) =>
        c.id === conversationId
          ? {
              ...c,
              ...(folder !== undefined ? { folder } : {}),
              ...(category !== undefined ? { category } : {}),
            }
          : c
      )
    );
    if (
      token &&
      !isDemoMode &&
      !String(conversationId).startsWith('conv-temp-') &&
      !String(conversationId).startsWith('conv-draft-')
    ) {
      try {
        await updateConversationApi(
          token,
          conversationId,
          {
            ...(folder !== undefined ? { folder } : {}),
            ...(category !== undefined ? { category } : {}),
          },
          onUnauthorized
        );
        showToast('Conversation updated');
      } catch (err) {
        showToast(err?.message || 'Failed to update folder/category.', 'error');
      }
    } else {
      showToast('Conversation updated');
    }
  };

  const editMessage = async (
    conversationId,
    messageId,
    nextContent,
    { regenerateAfter = true, provider, model, promptId } = {}
  ) => {
    const cleaned = String(nextContent || '').trim();
    if (!cleaned) return null;

    if (
      isDemoMode ||
      String(conversationId).startsWith('conv-draft-') ||
      String(conversationId).startsWith('conv-temp-')
    ) {
      const targetConv = conversations.find((c) => c.id === conversationId);
      if (!targetConv) return null;
      const idx = targetConv.messages.findIndex((m) => m.id === messageId);
      if (idx === -1) return null;

      const updatedMsg = {
        ...targetConv.messages[idx],
        content: cleaned,
        editedAt: new Date().toISOString(),
      };
      let nextMsgs = regenerateAfter
        ? [...targetConv.messages.slice(0, idx), updatedMsg]
        : targetConv.messages.map((m) => (m.id === messageId ? updatedMsg : m));

      if (regenerateAfter && updatedMsg.role === 'user') {
        const scopedDoc = documents.find((d) => d.id === targetConv.documentId);
        nextMsgs.push(
          buildDemoAssistantMessage(
            cleaned,
            scopedDoc,
            model ? `${provider || 'demo'}:${model}` : 'User Support Demo Mode'
          )
        );
      }

      setConversations((prev) =>
        prev.map((c) =>
          c.id === conversationId
            ? {
                ...c,
                messages: nextMsgs,
                messageCount: nextMsgs.length,
                lastMessagePreview: nextMsgs[nextMsgs.length - 1]?.content || null,
                updatedAt: new Date().toISOString(),
              }
            : c
        )
      );
      showToast(regenerateAfter ? 'Message updated & response regenerated' : 'Message updated');
      return true;
    }

    try {
      const res = await editMessageApi(
        token,
        conversationId,
        messageId,
        { content: cleaned, regenerateAfter, provider, model, promptId },
        onUnauthorized
      );
      setConversations((prev) =>
        prev.map((conv) => {
          if (conv.id !== conversationId) return conv;
          const idx = conv.messages.findIndex((m) => m.id === messageId);
          if (idx === -1) return conv;
          const updatedEdited = {
            ...conv.messages[idx],
            content: res.edited_message.content,
            editedAt: res.edited_message.edited_at,
          };
          const baseList = regenerateAfter
            ? [...conv.messages.slice(0, idx), updatedEdited]
            : conv.messages.map((m) => (m.id === messageId ? updatedEdited : m));
          if (res.assistant_message) {
            baseList.push({
              id: res.assistant_message.id,
              role: res.assistant_message.role,
              content: res.assistant_message.content,
              sources: res.assistant_message.sources || [],
              modelUsed: res.assistant_message.model_used,
              timestamp: res.assistant_message.created_at,
            });
          }
          return {
            ...conv,
            messages: baseList,
            messageCount: baseList.length,
            lastMessagePreview: baseList[baseList.length - 1]?.content || null,
            updatedAt: new Date().toISOString(),
          };
        })
      );
      showToast(regenerateAfter ? 'Message edited & regenerated' : 'Message updated');
      return res;
    } catch (err) {
      showToast(err?.message || 'Unable to edit message.', 'error');
      return null;
    }
  };

  const exportConversation = async (conversationId, format = 'txt', overrideConv = null) => {
    const conv = overrideConv || conversations.find((c) => c.id === conversationId);
    if (!conv) return;

    const isLocalOnly =
      isDemoMode ||
      Boolean(overrideConv) ||
      String(conv.id).startsWith('conv-draft-') ||
      String(conv.id).startsWith('conv-temp-');

    if (!isLocalOnly && token) {
      try {
        const { blob, filename } = await exportConversationApi(
          token,
          conv.id,
          format,
          onUnauthorized
        );
        triggerBlobDownload(blob, filename);
        showToast(`Exported conversation as ${format.toUpperCase()}`);
        return;
      } catch (err) {
        showToast(err?.message || 'Failed to export conversation.', 'error');
        return;
      }
    }

    const lines = [
      'Knowly AI — Conversation Export',
      `Title: ${conv.title || 'Conversation'}`,
      `Scope: ${conv.documentName || 'All Documents'}`,
      `Category: ${conv.category || 'General'} | Folder: ${conv.folder || 'Unfiled'}`,
      '========================================================================',
      '',
    ];
    for (const msg of conv.messages || []) {
      const label = msg.role === 'user' ? 'You' : `Knowly AI${msg.modelUsed ? ` (${msg.modelUsed})` : ''}`;
      lines.push(`[${label}]`);
      lines.push(msg.content || '');
      lines.push('------------------------------------------------');
      lines.push('');
    }
    const transcript = lines.join('\n');
    const safeSlug = String(conv.title || 'knowly_chat')
      .replace(/[^a-zA-Z0-9._-]+/g, '_')
      .slice(0, 48);

    if (format === 'pdf') {
      triggerBlobDownload(buildMinimalPdfBlob(transcript), `${safeSlug}.pdf`);
    } else {
      triggerBlobDownload(
        new Blob([transcript], { type: 'text/plain;charset=utf-8' }),
        `${safeSlug}.txt`
      );
    }
    showToast(`Exported conversation as ${format.toUpperCase()}`);
  };

  const regenerateMessage = async (conversationId, options = {}) => {
    if (!token || !conversationId) {
      return;
    }

    const { provider, model, promptId } = options;

    if (isDemoMode) {
      const targetConv = conversations.find((c) => c.id === conversationId);
      const lastUser = [...(targetConv?.messages || [])]
        .reverse()
        .find((m) => m.role === 'user');
      if (!lastUser) return;
      const scopedDoc = documents.find((d) => d.id === targetConv?.documentId);
      const regenerated = buildDemoAssistantMessage(
        lastUser.content,
        scopedDoc,
        model ? `${provider || 'demo'}:${model}` : 'User Support Demo Mode'
      );
      setConversations((prev) =>
        prev.map((conv) => {
          if (conv.id !== conversationId) return conv;
          const msgs = [...conv.messages];
          if (msgs.length > 0 && msgs[msgs.length - 1].role === 'assistant') {
            msgs[msgs.length - 1] = regenerated;
          } else {
            msgs.push(regenerated);
          }
          return {
            ...conv,
            updatedAt: regenerated.timestamp,
            messageCount: msgs.length,
            messages: msgs,
            messagesLoaded: true,
          };
        })
      );
      showToast('Response regenerated');
      return;
    }

    if (
      String(conversationId).startsWith('conv-draft-') ||
      String(conversationId).startsWith('conv-temp-')
    ) {
      return;
    }

    try {
      const res = await regenerateChatApi(
        token,
        conversationId,
        { provider, model, promptId },
        onUnauthorized
      );
      const updatedAssistant = {
        id: res.assistant_message.id,
        role: res.assistant_message.role,
        content: res.assistant_message.content,
        sources: res.assistant_message.sources || [],
        modelUsed: res.assistant_message.model_used,
        timestamp: res.assistant_message.created_at,
      };

      setConversations((prev) =>
        prev.map((conv) => {
          if (conv.id !== conversationId) return conv;
          const msgs = [...conv.messages];
          if (msgs.length > 0 && msgs[msgs.length - 1].role === 'assistant') {
            msgs[msgs.length - 1] = updatedAssistant;
          } else {
            msgs.push(updatedAssistant);
          }
          return {
            ...conv,
            updatedAt: updatedAssistant.timestamp,
            messageCount: msgs.length,
            messages: msgs,
            messagesLoaded: true,
          };
        })
      );
      showToast('Response regenerated');
      refreshWorkspace();
    } catch (err) {
      showToast(err?.message || 'Unable to regenerate response.', 'error');
    }
  };

  const clearConversation = async (conversationId) => {
    if (!conversationId) return;
    if (
      token &&
      !isDemoMode &&
      !String(conversationId).startsWith('conv-draft-') &&
      !String(conversationId).startsWith('conv-temp-')
    ) {
      try {
        await clearConversationApi(token, conversationId, onUnauthorized);
      } catch (err) {
        showToast(err?.message || 'Failed to clear conversation.', 'error');
        return;
      }
    }

    setConversations((prev) =>
      prev.map((conv) =>
        conv.id === conversationId
          ? {
              ...conv,
              messages: [],
              messageCount: 0,
              lastMessagePreview: null,
              updatedAt: new Date().toISOString(),
              messagesLoaded: true,
            }
          : conv
      )
    );
    showToast('Conversation cleared');
    if (token && !isDemoMode) {
      refreshWorkspace();
    }
  };

  const deleteConversation = async (conversationId) => {
    if (
      token &&
      !isDemoMode &&
      !String(conversationId).startsWith('conv-temp-') &&
      !String(conversationId).startsWith('conv-draft-')
    ) {
      try {
        await deleteConversationApi(token, conversationId, onUnauthorized);
      } catch (err) {
        showToast(err?.message || 'Failed to delete conversation.', 'error');
        return;
      }
    }

    setConversations((prev) => {
      const remaining = prev.filter((c) => c.id !== conversationId);
      if (activeConversationId === conversationId) {
        setActiveConversationId(remaining[0]?.id || null);
      }
      return remaining;
    });
    showToast('Conversation deleted');
    if (token && !isDemoMode) {
      refreshWorkspace();
    }
  };

  const generateSummary = async ({ documentId, summaryType, regenerate = false }) => {
    if (!token) {
      throw new Error('Authentication required.');
    }
    if (isDemoMode) {
      const targetDoc = documents.find((d) => d.id === documentId);
      const summaryText =
        targetDoc?.demoSummaries?.[summaryType] ||
        targetDoc?.excerpt ||
        `Demo ${summaryType} summary for ${targetDoc?.name || 'selected document'}.`;
      setDashboardCounts((prev) => ({
        ...prev,
        summariesGenerated: prev.summariesGenerated + 1,
      }));
      return {
        id: `sum-local-${documentId}-${summaryType}`,
        document_id: documentId,
        document_name: targetDoc?.name || 'Document',
        summary_type: summaryType,
        summary_text: summaryText,
        key_points: [
          `Covers core concepts from ${targetDoc?.name || 'this document'}.`,
          `Category: ${targetDoc?.category || 'Workspace'} (${targetDoc?.type || 'TXT'}).`,
        ],
        important_definitions: [],
        chapter_summaries: [],
        from_cache: false,
        updated_at: new Date().toISOString(),
      };
    }
    const res = await generateSummaryApi(
      token,
      { documentId, summaryType, regenerate },
      onUnauthorized
    );
    await refreshWorkspace();
    return res;
  };

  const listDocumentSummaries = useCallback(
    async (documentId) => {
      if (!token) return [];
      if (isDemoMode) {
        const targetDoc = documents.find((d) => d.id === documentId);
        if (!targetDoc?.demoSummaries) return [];
        return Object.entries(targetDoc.demoSummaries).map(([type, text]) => ({
          id: `sum-local-${documentId}-${type}`,
          document_id: documentId,
          document_name: targetDoc.name,
          summary_type: type,
          summary_text: text,
          key_points: [],
          important_definitions: [],
          chapter_summaries: [],
          updated_at: targetDoc.uploadedAt || new Date().toISOString(),
        }));
      }
      const res = await listSummariesApi(token, { documentId }, onUnauthorized);
      return res.summaries || [];
    },
    [token, isDemoMode, documents, onUnauthorized]
  );

  const searchDocuments = useCallback(
    async ({ q, fileType = 'ALL', mode = 'hybrid', limit = 15 }) => {
      if (!token) {
        return { query: q, mode, total: 0, results: [] };
      }
      if (isDemoMode) {
        const lower = String(q || '').trim().toLowerCase();
        const hits = documents
          .filter((d) => (fileType === 'ALL' ? true : d.type === fileType))
          .filter((d) => {
            if (!lower) return true;
            const hay = `${d.name} ${d.category} ${d.excerpt || ''}`.toLowerCase();
            return lower
              .split(/\s+/)
              .filter(Boolean)
              .some((term) => hay.includes(term));
          })
          .slice(0, limit)
          .map((d) => ({
            chunk_id: `chunk-local-${d.id}`,
            document_id: d.id,
            document_name: d.name,
            file_type: d.type,
            match_type: mode,
            page_number: 1,
            score: 0.92,
            uploaded_at: d.uploadedAt,
            snippet: d.excerpt || `${d.name} (${d.category})`,
          }));
        return { query: q, mode, total: hits.length, results: hits };
      }
      return searchDocumentsApi(token, { q, fileType, mode, limit }, onUnauthorized);
    },
    [token, isDemoMode, documents, onUnauthorized]
  );

  const recordSummaryGenerated = (docName, lengthLabel) => {
    setDashboardCounts((prev) => ({
      ...prev,
      summariesGenerated: prev.summariesGenerated + 1,
    }));
    setActivities((prev) => [
      {
        id: `act-${Date.now()}`,
        type: 'summary',
        title: `Previewed ${lengthLabel} summary for ${docName}`,
        timestamp: new Date().toISOString(),
      },
      ...prev,
    ]);
  };

  const updateUserProfile = async (nextProfile) => {
    if (authUser) {
      try {
        await updateAuthProfile({
          fullName: nextProfile.name,
          role: nextProfile.role,
        });
      } catch (err) {
        showToast(err?.message || 'Failed to update profile settings', 'error');
        return false;
      }
    }
    setUserProfile(nextProfile);
    showToast('Profile settings saved');
    if (token && !isDemoMode) {
      refreshWorkspace();
    }
    return true;
  };

  const updatePreferences = (partial) => {
    setPreferences((prev) => ({ ...prev, ...partial }));
  };

  const resetDemoData = () => {
    const nextProfile = authUser
      ? {
          ...INITIAL_USER_PROFILE,
          name: authUser.full_name,
          email: authUser.email,
          role: authUser.role || INITIAL_USER_PROFILE.role,
        }
      : INITIAL_USER_PROFILE;
    setUserProfile(nextProfile);
    setPreferences(INITIAL_PREFERENCES);
    showToast('Workspace preferences reset to defaults');
    if (token && !isDemoMode) {
      refreshWorkspace();
    }
    return nextProfile;
  };

  const totalQuestionsAsked = dashboardCounts.questionsAsked;
  const summariesGenerated = dashboardCounts.summariesGenerated;
  const totalStorageBytes = useMemo(() => {
    if (dashboardCounts.storageUsedBytes > 0) {
      return dashboardCounts.storageUsedBytes;
    }
    return documents.reduce((acc, doc) => acc + (doc.sizeBytes || 0), 0);
  }, [dashboardCounts.storageUsedBytes, documents]);

  const value = {
    documents,
    conversations,
    activeConversationId,
    setActiveConversationId,
    activities,
    summariesGenerated,
    totalQuestionsAsked,
    totalStorageBytes,
    aiStatus,
    availableModels,
    promptPresets,
    chatCategories: CHAT_CATEGORIES,
    isLoadingWorkspace,
    userProfile: effectiveUserProfile,
    preferences,
    toasts,
    showToast,
    refreshWorkspace,
    uploadDocuments,
    addDocuments,
    deleteDocument,
    getDocumentAnalysis,
    compareDocuments,
    createConversation,
    createPersistedConversation,
    loadConversationDetail,
    sendMessage,
    editMessage,
    exportConversation,
    regenerateMessage,
    clearConversation,
    updateConversationScope,
    updateConversationMeta,
    renameConversation,
    toggleStarConversation,
    togglePinConversation,
    deleteConversation,
    generateSummary,
    listDocumentSummaries,
    searchDocuments,
    recordSummaryGenerated,
    updateUserProfile,
    updatePreferences,
    resetDemoData,
  };

  return (
    <KnowlyContext.Provider value={value}>{children}</KnowlyContext.Provider>
  );
}
