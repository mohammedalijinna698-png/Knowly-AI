import { AuthApiError, formatHttpFallbackError } from './authApi';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function apiRequest(path, { token, method = 'GET', body, headers = {}, onUnauthorized } = {}) {
  const url = `${API_BASE_URL}${path}`;
  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData;

  const requestHeaders = {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(!isFormData && body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    ...headers,
  };

  let response;
  try {
    response = await fetch(url, {
      method,
      headers: requestHeaders,
      body: isFormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new AuthApiError(
      'Unable to reach the Knowly AI backend server. Please verify the API is running.',
      { status: 0, code: 'NETWORK_ERROR' }
    );
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    if (response.status === 401 && typeof onUnauthorized === 'function') {
      onUnauthorized(data?.detail);
    }
    throw new AuthApiError(
      data?.detail || formatHttpFallbackError(response.status),
      {
        status: response.status,
        code: data?.error_code || `HTTP_${response.status}`,
      }
    );
  }

  return data;
}

export function fetchHealthApi() {
  return apiRequest('/api/health');
}

export function fetchDashboardOverviewApi(token, onUnauthorized) {
  return apiRequest('/api/dashboard/overview', { token, onUnauthorized });
}

export function listDocumentsApi(token, params = {}, onUnauthorized) {
  const qs = new URLSearchParams();
  if (params.fileType && params.fileType !== 'ALL') qs.set('file_type', params.fileType);
  if (params.search) qs.set('search', params.search);
  const query = qs.toString();
  return apiRequest(`/api/documents${query ? `?${query}` : ''}`, {
    token,
    onUnauthorized,
  });
}

export function uploadDocumentApi(token, file, category = 'Uploaded', onUnauthorized) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('category', category);
  return apiRequest('/api/documents/upload', {
    token,
    method: 'POST',
    body: formData,
    onUnauthorized,
  });
}

export function uploadDocumentsBatchApi(token, files, category = 'Uploaded', onUnauthorized) {
  const formData = new FormData();
  for (const file of files) {
    formData.append('files', file);
  }
  formData.append('category', category);
  return apiRequest('/api/documents/upload-batch', {
    token,
    method: 'POST',
    body: formData,
    onUnauthorized,
  });
}

export function getDocumentAnalysisApi(token, documentId, onUnauthorized) {
  return apiRequest(`/api/documents/${documentId}/analysis`, {
    token,
    onUnauthorized,
  });
}

export function compareDocumentsApi(
  token,
  { documentIds, focus = '', allowExtractiveFallback = true },
  onUnauthorized
) {
  return apiRequest('/api/documents/compare', {
    token,
    method: 'POST',
    body: {
      document_ids: documentIds,
      ...(focus && focus.trim() ? { focus: focus.trim() } : {}),
      allow_extractive_fallback: Boolean(allowExtractiveFallback),
    },
    onUnauthorized,
  });
}

export function getDocumentChunksApi(token, documentId, onUnauthorized) {
  return apiRequest(`/api/documents/${documentId}/chunks?limit=25`, {
    token,
    onUnauthorized,
  });
}

export function deleteDocumentApi(token, documentId, onUnauthorized) {
  return apiRequest(`/api/documents/${documentId}`, {
    token,
    method: 'DELETE',
    onUnauthorized,
  });
}

export function listConversationsApi(token, paramsOrCb = {}, maybeOnUnauthorized) {
  let params = paramsOrCb;
  let onUnauthorized = maybeOnUnauthorized;
  if (typeof paramsOrCb === 'function') {
    params = {};
    onUnauthorized = paramsOrCb;
  }
  const qs = new URLSearchParams();
  if (params?.search) qs.set('search', params.search);
  if (params?.starred !== undefined) qs.set('starred', String(params.starred));
  if (params?.pinned !== undefined) qs.set('pinned', String(params.pinned));
  if (params?.folder) qs.set('folder', params.folder);
  if (params?.category) qs.set('category', params.category);
  const query = qs.toString();
  return apiRequest(`/api/history/conversations${query ? `?${query}` : ''}`, {
    token,
    onUnauthorized,
  });
}

export function createConversationApi(
  token,
  { title, documentId, pinned = false, folder, category = 'General' } = {},
  onUnauthorized
) {
  return apiRequest('/api/history/conversations', {
    token,
    method: 'POST',
    body: {
      ...(title ? { title } : {}),
      ...(documentId && documentId !== 'all' ? { document_id: documentId } : {}),
      pinned: Boolean(pinned),
      ...(folder ? { folder } : {}),
      category,
    },
    onUnauthorized,
  });
}

export function getConversationDetailApi(token, conversationId, onUnauthorized) {
  return apiRequest(`/api/history/conversations/${conversationId}`, {
    token,
    onUnauthorized,
  });
}

export function updateConversationApi(token, conversationId, payload, onUnauthorized) {
  return apiRequest(`/api/history/conversations/${conversationId}`, {
    token,
    method: 'PATCH',
    body: payload,
    onUnauthorized,
  });
}

export function editMessageApi(
  token,
  conversationId,
  messageId,
  { content, regenerateAfter = true, provider, model, promptId, temperature } = {},
  onUnauthorized
) {
  return apiRequest(
    `/api/history/conversations/${conversationId}/messages/${messageId}`,
    {
      token,
      method: 'PATCH',
      body: {
        content,
        regenerate_after: Boolean(regenerateAfter),
        ...(provider ? { provider } : {}),
        ...(model ? { model } : {}),
        ...(promptId ? { prompt_id: promptId } : {}),
        ...(temperature !== undefined && temperature !== null ? { temperature } : {}),
      },
      onUnauthorized,
    }
  );
}

export async function exportConversationApi(
  token,
  conversationId,
  format = 'txt',
  onUnauthorized
) {
  const url = `${API_BASE_URL}/api/history/conversations/${conversationId}/export?format=${encodeURIComponent(format)}`;
  const response = await fetch(url, {
    method: 'GET',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });

  if (!response.ok) {
    if (response.status === 401 && typeof onUnauthorized === 'function') {
      onUnauthorized('Session expired');
    }
    throw new AuthApiError(formatHttpFallbackError(response.status), {
      status: response.status,
    });
  }

  const blob = await response.blob();
  const disposition = response.headers.get('content-disposition') || '';
  const match = /filename="?([^"]+)"?/i.exec(disposition);
  const filename = match?.[1] || `knowly_conversation.${format}`;
  return { blob, filename };
}

export function deleteConversationApi(token, conversationId, onUnauthorized) {
  return apiRequest(`/api/history/conversations/${conversationId}`, {
    token,
    method: 'DELETE',
    onUnauthorized,
  });
}

export function getAiStatusApi(token, onUnauthorized) {
  return apiRequest('/api/chat/status', { token, onUnauthorized });
}

export function listModelCatalogApi(token, onUnauthorized) {
  return apiRequest('/api/chat/models', { token, onUnauthorized });
}

export function listPromptsApi(token, onUnauthorized) {
  return apiRequest('/api/prompts', { token, onUnauthorized });
}

export function askChatApi(
  token,
  {
    question,
    conversationId,
    documentId,
    provider,
    model,
    promptId,
    temperature,
    temporary = false,
    temporaryHistory = [],
    allowExtractiveFallback = false,
  },
  onUnauthorized
) {
  const isDraft =
    !conversationId ||
    String(conversationId).startsWith('conv-temp-') ||
    String(conversationId).startsWith('conv-draft-');

  return apiRequest('/api/chat', {
    token,
    method: 'POST',
    body: {
      question,
      ...(!isDraft && !temporary ? { conversation_id: conversationId } : {}),
      ...(documentId && documentId !== 'all' ? { document_id: documentId } : {}),
      ...(provider ? { provider } : {}),
      ...(model ? { model } : {}),
      ...(promptId ? { prompt_id: promptId } : {}),
      ...(temperature !== undefined && temperature !== null ? { temperature } : {}),
      ...(temporary ? { temporary: true, temporary_history: temporaryHistory } : {}),
      ...(allowExtractiveFallback ? { allow_extractive_fallback: true } : {}),
    },
    onUnauthorized,
  });
}

export async function streamChatApi(
  token,
  {
    question,
    conversationId,
    documentId,
    provider,
    model,
    promptId,
    temperature,
    temporary = false,
    temporaryHistory = [],
  },
  { onMeta, onDelta, onDone, onError, signal, onUnauthorized } = {}
) {
  const isDraft =
    !conversationId ||
    String(conversationId).startsWith('conv-temp-') ||
    String(conversationId).startsWith('conv-draft-');

  const url = `${API_BASE_URL}/api/chat/stream`;
  const response = await fetch(url, {
    method: 'POST',
    signal,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      question,
      ...(!isDraft && !temporary ? { conversation_id: conversationId } : {}),
      ...(documentId && documentId !== 'all' ? { document_id: documentId } : {}),
      ...(provider ? { provider } : {}),
      ...(model ? { model } : {}),
      ...(promptId ? { prompt_id: promptId } : {}),
      ...(temperature !== undefined && temperature !== null ? { temperature } : {}),
      ...(temporary ? { temporary: true, temporary_history: temporaryHistory } : {}),
    }),
  });

  if (!response.ok) {
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (response.status === 401 && typeof onUnauthorized === 'function') {
      onUnauthorized(data?.detail);
    }
    throw new AuthApiError(
      data?.detail || formatHttpFallbackError(response.status),
      {
        status: response.status,
        code: data?.error_code || `HTTP_${response.status}`,
      }
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const blocks = buffer.split('\n\n');
    buffer = blocks.pop() || '';

    for (const block of blocks) {
      if (!block.trim()) continue;
      let eventName = 'message';
      let dataStr = '{}';
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataStr = line.slice(5).trim();
        }
      }
      let payload = {};
      try {
        payload = JSON.parse(dataStr);
      } catch {
        payload = {};
      }
      if (eventName === 'meta' && typeof onMeta === 'function') onMeta(payload);
      if (eventName === 'delta' && typeof onDelta === 'function') onDelta(payload);
      if (eventName === 'done' && typeof onDone === 'function') onDone(payload);
      if (eventName === 'error') {
        if (typeof onError === 'function') onError(payload);
        throw new AuthApiError(payload?.detail || 'AI stream error.', {
          status: 502,
          code: payload?.error_code || 'STREAM_ERROR',
        });
      }
    }
  }
}

export function regenerateChatApi(
  token,
  conversationId,
  { provider, model, promptId, temperature } = {},
  onUnauthorized
) {
  return apiRequest('/api/chat/regenerate', {
    token,
    method: 'POST',
    body: {
      conversation_id: conversationId,
      ...(provider ? { provider } : {}),
      ...(model ? { model } : {}),
      ...(promptId ? { prompt_id: promptId } : {}),
      ...(temperature !== undefined && temperature !== null ? { temperature } : {}),
    },
    onUnauthorized,
  });
}

export function clearConversationApi(token, conversationId, onUnauthorized) {
  return apiRequest(`/api/history/conversations/${conversationId}/clear`, {
    token,
    method: 'POST',
    onUnauthorized,
  });
}

export function generateSummaryApi(
  token,
  { documentId, summaryType = 'medium', regenerate = false },
  onUnauthorized
) {
  return apiRequest('/api/summaries', {
    token,
    method: 'POST',
    body: {
      document_id: documentId,
      summary_type: summaryType,
      regenerate: Boolean(regenerate),
    },
    onUnauthorized,
  });
}

export function listSummariesApi(
  token,
  { documentId, summaryType } = {},
  onUnauthorized
) {
  const qs = new URLSearchParams();
  if (documentId) qs.set('document_id', documentId);
  if (summaryType) qs.set('summary_type', summaryType);
  const query = qs.toString();
  return apiRequest(`/api/summaries${query ? `?${query}` : ''}`, {
    token,
    onUnauthorized,
  });
}

export function searchDocumentsApi(
  token,
  { q, fileType, mode = 'hybrid', limit = 10 },
  onUnauthorized
) {
  const qs = new URLSearchParams({ q, mode, limit: String(limit) });
  if (fileType && fileType !== 'ALL') qs.set('file_type', fileType);
  return apiRequest(`/api/search?${qs.toString()}`, { token, onUnauthorized });
}


// -------------------- Phase 4: Multimodal AI --------------------

export function analyzeImageApi(token, { file, question, documentId }, onUnauthorized) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('question', question || 'Analyze this image.');
  if (documentId && documentId !== 'all') formData.append('document_id', documentId);
  return apiRequest('/api/multimodal/analyze-image', {
    token,
    method: 'POST',
    body: formData,
    onUnauthorized,
  });
}

export function transcribeAudioApi(token, { file, language }, onUnauthorized) {
  const formData = new FormData();
  formData.append('file', file);
  if (language) formData.append('language', language);
  return apiRequest('/api/multimodal/transcribe', {
    token,
    method: 'POST',
    body: formData,
    onUnauthorized,
  });
}

export function voiceChatApi(token, { message, documentId, history = [] }, onUnauthorized) {
  return apiRequest('/api/multimodal/voice-chat', {
    token,
    method: 'POST',
    body: {
      message,
      ...(documentId && documentId !== 'all' ? { document_id: documentId } : {}),
      history,
    },
    onUnauthorized,
  });
}

export async function textToSpeechApi(token, { text, voice = 'alloy' }, onUnauthorized) {
  const url = `${API_BASE_URL}/api/multimodal/tts`;
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ text, voice }),
  });
  if (!response.ok) {
    if (response.status === 401 && typeof onUnauthorized === 'function') onUnauthorized();
    throw new AuthApiError(formatHttpFallbackError(response.status), { status: response.status });
  }
  return response.blob();
}

export function analyzeVideoApi(token, { file, question, transcriptHint, documentId }, onUnauthorized) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('question', question || 'Summarize this video.');
  if (transcriptHint) formData.append('transcript_hint', transcriptHint);
  if (documentId && documentId !== 'all') formData.append('document_id', documentId);
  return apiRequest('/api/multimodal/analyze-video', {
    token,
    method: 'POST',
    body: formData,
    onUnauthorized,
  });
}

// -------------------- Phase 5: Research & Search --------------------

export function webSearchApi(token, { query, maxResults = 5, includeDocuments = true }, onUnauthorized) {
  return apiRequest('/api/research/search', {
    token,
    method: 'POST',
    body: { query, max_results: maxResults, include_documents: includeDocuments },
    onUnauthorized,
  });
}

export function analyzeUrlsApi(token, { urls, question }, onUnauthorized) {
  return apiRequest('/api/research/analyze-urls', {
    token,
    method: 'POST',
    body: { urls, ...(question ? { question } : {}) },
    onUnauthorized,
  });
}

export function generateResearchReportApi(token, { query, urls = [], documentIds = [] }, onUnauthorized) {
  return apiRequest('/api/research/report', {
    token,
    method: 'POST',
    body: { query, urls, document_ids: documentIds },
    onUnauthorized,
  });
}

export function listResearchHistoryApi(token, onUnauthorized) {
  return apiRequest('/api/research/history', { token, onUnauthorized });
}

export function deleteResearchReportApi(token, reportId, onUnauthorized) {
  return apiRequest(`/api/research/history/${reportId}`, {
    token,
    method: 'DELETE',
    onUnauthorized,
  });
}

export async function exportResearchReportApi(token, reportId, format = 'md', onUnauthorized) {
  const url = `${API_BASE_URL}/api/research/history/${reportId}/export?format=${encodeURIComponent(format)}`;
  const response = await fetch(url, {
    method: 'GET',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    if (response.status === 401 && typeof onUnauthorized === 'function') onUnauthorized();
    throw new AuthApiError(formatHttpFallbackError(response.status), { status: response.status });
  }
  const blob = await response.blob();
  const disp = response.headers.get('content-disposition') || '';
  const m = /filename="?([^"]+)"?/i.exec(disp);
  return { blob, filename: m?.[1] || `knowly_research.${format}` };
}

// -------------------- Phase 6: Productivity Tools --------------------

export function runProductivityToolApi(token, payload, onUnauthorized) {
  return apiRequest('/api/productivity/generate', {
    token,
    method: 'POST',
    body: payload,
    onUnauthorized,
  });
}

// -------------------- Phase 7: Personal AI Memory --------------------

export function getMemoryStateApi(token, onUnauthorized) {
  return apiRequest('/api/memory', { token, onUnauthorized });
}

export function updateMemoryInstructionsApi(token, { customInstructions, preferences }, onUnauthorized) {
  return apiRequest('/api/memory/instructions', {
    token,
    method: 'PUT',
    body: {
      custom_instructions: customInstructions,
      ...(preferences !== undefined ? { preferences } : {}),
    },
    onUnauthorized,
  });
}

export function createMemoryApi(token, payload, onUnauthorized) {
  return apiRequest('/api/memory', {
    token,
    method: 'POST',
    body: payload,
    onUnauthorized,
  });
}

export function updateMemoryApi(token, memoryId, payload, onUnauthorized) {
  return apiRequest(`/api/memory/${memoryId}`, {
    token,
    method: 'PATCH',
    body: payload,
    onUnauthorized,
  });
}

export function deleteMemoryApi(token, memoryId, onUnauthorized) {
  return apiRequest(`/api/memory/${memoryId}`, {
    token,
    method: 'DELETE',
    onUnauthorized,
  });
}

export function clearAllMemoriesApi(token, onUnauthorized) {
  return apiRequest('/api/memory', {
    token,
    method: 'DELETE',
    onUnauthorized,
  });
}

// -------------------- Phase 8: Advanced AI Agents --------------------

export function runAgentTaskApi(token, { agentType, goal, documentId, runInBackground = false }, onUnauthorized) {
  if (!token || !token.trim()) {
    const message = 'Your sign-in is missing or expired. Please sign in again.';
    if (typeof onUnauthorized === 'function') onUnauthorized(message);
    throw new AuthApiError(message, { status: 401, code: 'AUTHENTICATION_REQUIRED' });
  }

  return apiRequest('/api/agents/run', {
    token,
    method: 'POST',
    body: {
      agent_type: agentType,
      goal,
      ...(documentId && documentId !== 'all' ? { document_id: documentId } : {}),
      run_in_background: Boolean(runInBackground),
    },
    onUnauthorized,
  });
}

export function listAgentTasksApi(token, onUnauthorized) {
  return apiRequest('/api/agents/tasks', { token, onUnauthorized });
}

export function deleteAgentTaskApi(token, taskId, onUnauthorized) {
  return apiRequest(`/api/agents/tasks/${taskId}`, {
    token,
    method: 'DELETE',
    onUnauthorized,
  });
}

// -------------------- Phase 9: Billing & Admin --------------------

export function listPlansApi(token, onUnauthorized) {
  return apiRequest('/api/billing/plans', { token, onUnauthorized });
}

export function getSubscriptionApi(token, onUnauthorized) {
  return apiRequest('/api/billing/subscription', { token, onUnauthorized });
}

export function checkoutPlanApi(token, planCode, onUnauthorized) {
  return apiRequest('/api/billing/checkout', {
    token,
    method: 'POST',
    body: { plan_code: planCode },
    onUnauthorized,
  });
}

export function getAdminOverviewApi(token, onUnauthorized) {
  return apiRequest('/api/admin/overview', { token, onUnauthorized });
}

export function listAdminUsersApi(token, onUnauthorized) {
  return apiRequest('/api/admin/users', { token, onUnauthorized });
}

export function updateAdminUserApi(token, userId, payload, onUnauthorized) {
  return apiRequest(`/api/admin/users/${userId}`, {
    token,
    method: 'PATCH',
    body: payload,
    onUnauthorized,
  });
}

export function getAdminUsageApi(token, onUnauthorized) {
  return apiRequest('/api/admin/usage', { token, onUnauthorized });
}

export function getAdminErrorsApi(token, onUnauthorized) {
  return apiRequest('/api/admin/errors', { token, onUnauthorized });
}

export function getAdminMonitoringApi(token, onUnauthorized) {
  return apiRequest('/api/admin/monitoring', { token, onUnauthorized });
}

export function triggerAdminBackupApi(token, onUnauthorized) {
  return apiRequest('/api/admin/backup', {
    token,
    method: 'POST',
    onUnauthorized,
  });
}
