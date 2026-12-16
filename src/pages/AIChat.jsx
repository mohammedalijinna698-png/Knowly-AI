import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  BrainCircuit,
  Check,
  Copy,
  Download,
  EyeOff,
  FileText,
  Folder,
  History,
  Loader2,
  MessageSquare,
  PanelLeft,
  Pencil,
  Pin,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Sparkles,
  Square,
  Star,
  Tag,
  Trash2,
  X,
} from 'lucide-react';
import MarkdownRenderer from '../components/common/MarkdownRenderer';
import { useKnowly } from '../context/useKnowly';
import { SUGGESTED_QUESTIONS, formatRelativeDate, formatTime } from '../data/demoData';

export default function AIChat() {
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    documents,
    conversations,
    activeConversationId,
    setActiveConversationId,
    availableModels,
    promptPresets,
    chatCategories,
    createConversation,
    createPersistedConversation,
    loadConversationDetail,
    sendMessage,
    editMessage,
    exportConversation,
    regenerateMessage,
    clearConversation,
    renameConversation,
    togglePinConversation,
    toggleStarConversation,
    updateConversationMeta,
    deleteConversation,
    updateConversationScope,
    userProfile,
    showToast,
  } = useKnowly();

  const [input, setInput] = useState('');
  const [conversationSearch, setConversationSearch] = useState('');
  const [threadFilter, setThreadFilter] = useState('all'); // 'all' | 'pinned' | 'starred'
  const [folderFilter, setFolderFilter] = useState('ALL');
  const [categoryFilter, setCategoryFilter] = useState('ALL');
  const [unscopedDocId, setUnscopedDocId] = useState('all');

  const [selectedModelId, setSelectedModelId] = useState('');
  const [selectedPromptId, setSelectedPromptId] = useState('default_rag');

  const [isTemporaryMode, setIsTemporaryMode] = useState(false);
  const [tempMessages, setTempMessages] = useState([]);
  const [tempDocId, setTempDocId] = useState('all');

  const [isSending, setIsSending] = useState(false);
  const [isCreatingConversation, setIsCreatingConversation] = useState(false);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [copiedMsgId, setCopiedMsgId] = useState(null);
  const [showThreads, setShowThreads] = useState(true);
  const [confirmClearOpen, setConfirmClearOpen] = useState(false);
  const [exportMenuOpen, setExportMenuOpen] = useState(false);
  const [organizeOpen, setOrganizeOpen] = useState(false);
  const [folderDraft, setFolderDraft] = useState('');
  const [categoryDraft, setCategoryDraft] = useState('General');

  const [renamingConvId, setRenamingConvId] = useState(null);
  const [renameValue, setRenameValue] = useState('');

  const [editingMsgId, setEditingMsgId] = useState(null);
  const [editingMsgText, setEditingMsgText] = useState('');
  const [selectedCitation, setSelectedCitation] = useState(null);

  const abortControllerRef = useRef(null);
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);

  const activeModelOption = useMemo(() => {
    if (selectedModelId) {
      return availableModels.find((m) => m.id === selectedModelId) || availableModels[0];
    }
    return availableModels.find((m) => m.is_default) || availableModels[0];
  }, [availableModels, selectedModelId]);

  const folderOptions = useMemo(() => {
    const set = new Set();
    conversations.forEach((c) => {
      if (c.folder && c.folder.trim()) set.add(c.folder.trim());
    });
    return Array.from(set).sort();
  }, [conversations]);

  const convParam = searchParams.get('convId');
  const activeConversation = isTemporaryMode
    ? null
    : (convParam && conversations.find((c) => c.id === convParam)) ||
      conversations.find((c) => c.id === activeConversationId) ||
      conversations[0] ||
      null;

  const visibleConversations = useMemo(() => {
    const query = conversationSearch.trim().toLowerCase();
    const list = conversations.filter((conv) => {
      if (threadFilter === 'pinned' && !conv.pinned) return false;
      if (threadFilter === 'starred' && !conv.starred) return false;
      if (folderFilter !== 'ALL') {
        if (folderFilter === '__unfiled__' && conv.folder) return false;
        if (folderFilter !== '__unfiled__' && (conv.folder || '') !== folderFilter) {
          return false;
        }
      }
      if (categoryFilter !== 'ALL' && (conv.category || 'General') !== categoryFilter) {
        return false;
      }
      if (!query) return true;
      const msgHit = (conv.messages || []).some((m) =>
        m.content.toLowerCase().includes(query)
      );
      return (
        msgHit ||
        `${conv.title} ${conv.documentName || ''} ${conv.folder || ''} ${conv.category || ''} ${
          conv.lastMessagePreview || ''
        }`
          .toLowerCase()
          .includes(query)
      );
    });
    return [...list].sort(
      (a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned))
    );
  }, [conversations, conversationSearch, threadFilter, folderFilter, categoryFilter]);

  const selectedDocId = isTemporaryMode
    ? tempDocId
    : activeConversation
      ? activeConversation.documentId || 'all'
      : unscopedDocId;

  const isPersistedConv = Boolean(
    !isTemporaryMode &&
      activeConversation &&
      !String(activeConversation.id).startsWith('conv-draft-') &&
      !String(activeConversation.id).startsWith('conv-temp-')
  );

  useEffect(() => {
    if (!isTemporaryMode && activeConversation && !activeConversation.messagesLoaded) {
      loadConversationDetail(activeConversation.id);
    }
  }, [isTemporaryMode, activeConversation, loadConversationDetail]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [
    isTemporaryMode,
    tempMessages.length,
    activeConversation?.messages?.length,
    isSending,
    isRegenerating,
  ]);

  useEffect(() => {
    if (input === '' && textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  }, [input]);

  const userInitials = userProfile.name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((n) => n[0].toUpperCase())
    .join('');

  const handleSelectConversation = (convId) => {
    setIsTemporaryMode(false);
    setEditingMsgId(null);
    setExportMenuOpen(false);
    setActiveConversationId(convId);
    setSearchParams({ convId });
  };

  const handleNewChat = async () => {
    if (isCreatingConversation) return;
    setIsTemporaryMode(false);
    setIsCreatingConversation(true);
    setConfirmClearOpen(false);
    setEditingMsgId(null);
    try {
      const newId = await createPersistedConversation(selectedDocId);
      if (newId) {
        setSearchParams({ convId: newId });
      }
    } finally {
      setIsCreatingConversation(false);
    }
  };

  const handleToggleTemporaryMode = () => {
    setIsTemporaryMode((prev) => {
      const next = !prev;
      if (next) {
        setTempMessages([]);
        showToast('Temporary Chat Mode enabled — messages will not be saved');
      } else {
        setTempMessages([]);
        showToast('Returned to saved chat history');
      }
      return next;
    });
    setEditingMsgId(null);
    setExportMenuOpen(false);
  };

  const handleScopeChange = (nextDocId) => {
    if (isTemporaryMode) {
      setTempDocId(nextDocId);
    } else if (activeConversation) {
      updateConversationScope(activeConversation.id, nextDocId);
    } else {
      setUnscopedDocId(nextDocId);
    }
  };

  const handleStopStream = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
      setIsSending(false);
      showToast('Generation stopped');
    }
  };

  const handleSend = async (textToSend = input) => {
    const trimmed = textToSend.trim();
    if (!trimmed || isSending || isRegenerating) return;

    if (textToSend === input) {
      setInput('');
    }
    setExportMenuOpen(false);
    const controller = new AbortController();
    abortControllerRef.current = controller;
    setIsSending(true);

    const modelOpts = {
      provider: activeModelOption?.provider,
      model: activeModelOption?.model,
      promptId: selectedPromptId,
      stream: true,
      signal: controller.signal,
    };

    try {
      if (isTemporaryMode) {
        const tempUser = {
          id: `temp-u-${Date.now()}`,
          role: 'user',
          content: trimmed,
          sources: [],
          timestamp: new Date().toISOString(),
        };
        const historySnapshot = tempMessages.map((m) => ({
          role: m.role,
          content: m.content,
        }));
        setTempMessages((prev) => [...prev, tempUser]);

        await sendMessage('temp-chat', trimmed, selectedDocId, {
          ...modelOpts,
          temporary: true,
          temporaryHistory: historySnapshot,
          onTemporaryUpdate: ({ assistantMessage }) => {
            setTempMessages((prev) => {
              const withoutStream = prev.filter(
                (m) => m.id !== assistantMessage.id && !m.isStreaming
              );
              return [...withoutStream, assistantMessage];
            });
          },
        });
      } else {
        let targetConvId = activeConversation?.id;
        if (!targetConvId) {
          targetConvId = createConversation(selectedDocId);
        }
        await sendMessage(targetConvId, trimmed, selectedDocId, modelOpts);
      }
    } finally {
      abortControllerRef.current = null;
      setIsSending(false);
    }
  };

  const handleRegenerate = async () => {
    if (!isPersistedConv || isSending || isRegenerating) return;
    setIsRegenerating(true);
    try {
      await regenerateMessage(activeConversation.id, {
        provider: activeModelOption?.provider,
        model: activeModelOption?.model,
        promptId: selectedPromptId,
      });
    } finally {
      setIsRegenerating(false);
    }
  };

  const handleCopyMessage = async (msg) => {
    if (!msg?.content) return;
    try {
      await navigator.clipboard.writeText(msg.content);
      setCopiedMsgId(msg.id);
      showToast('Response copied to clipboard');
      window.setTimeout(() => {
        setCopiedMsgId((prev) => (prev === msg.id ? null : prev));
      }, 1800);
    } catch {
      showToast('Clipboard permission unavailable in this browser', 'error');
    }
  };

  const startEditMessage = (msg) => {
    setEditingMsgId(msg.id);
    setEditingMsgText(msg.content);
  };

  const submitEditMessage = async (msg, regenerateAfter) => {
    const cleaned = editingMsgText.trim();
    if (!cleaned) return;
    setEditingMsgId(null);

    if (isTemporaryMode) {
      const idx = tempMessages.findIndex((m) => m.id === msg.id);
      if (idx === -1) return;
      const updatedUser = {
        ...tempMessages[idx],
        content: cleaned,
        editedAt: new Date().toISOString(),
      };
      const prior = tempMessages.slice(0, idx);
      if (!regenerateAfter) {
        setTempMessages((prev) =>
          prev.map((m) => (m.id === msg.id ? updatedUser : m))
        );
        return;
      }
      setTempMessages([...prior, updatedUser]);
      setIsSending(true);
      try {
        await sendMessage('temp-chat', cleaned, selectedDocId, {
          provider: activeModelOption?.provider,
          model: activeModelOption?.model,
          promptId: selectedPromptId,
          stream: true,
          temporary: true,
          temporaryHistory: prior.map((m) => ({ role: m.role, content: m.content })),
          onTemporaryUpdate: ({ assistantMessage }) => {
            setTempMessages([...prior, updatedUser, assistantMessage]);
          },
        });
      } finally {
        setIsSending(false);
      }
      return;
    }

    if (!activeConversation) return;
    setIsSending(regenerateAfter);
    try {
      await editMessage(activeConversation.id, msg.id, cleaned, {
        regenerateAfter,
        provider: activeModelOption?.provider,
        model: activeModelOption?.model,
        promptId: selectedPromptId,
      });
    } finally {
      setIsSending(false);
    }
  };

  const handleConfirmClear = async () => {
    if (isTemporaryMode) {
      setTempMessages([]);
      setConfirmClearOpen(false);
      showToast('Temporary chat cleared');
      return;
    }
    if (!activeConversation) return;
    await clearConversation(activeConversation.id);
    setConfirmClearOpen(false);
  };

  const handleExport = async (format) => {
    setExportMenuOpen(false);
    if (isTemporaryMode) {
      const doc = documents.find((d) => d.id === tempDocId);
      await exportConversation('temp-chat', format, {
        id: 'temp-chat',
        title: 'Temporary Chat Session',
        documentName: doc ? doc.name : 'All Documents',
        category: 'Temporary',
        folder: 'Ephemeral',
        messages: tempMessages,
      });
      return;
    }
    if (!activeConversation) return;
    await exportConversation(activeConversation.id, format);
  };

  const openOrganizeModal = () => {
    if (!activeConversation) return;
    setFolderDraft(activeConversation.folder || '');
    setCategoryDraft(activeConversation.category || 'General');
    setOrganizeOpen(true);
  };

  const saveOrganization = async (e) => {
    e.preventDefault();
    if (!activeConversation) return;
    await updateConversationMeta(activeConversation.id, {
      folder: folderDraft.trim(),
      category: categoryDraft,
    });
    setOrganizeOpen(false);
  };

  const startRename = (conv, e) => {
    e?.stopPropagation();
    setRenamingConvId(conv.id);
    setRenameValue(conv.title);
  };

  const submitRename = async (convId) => {
    if (renameValue.trim()) {
      await renameConversation(convId, renameValue.trim());
    }
    setRenamingConvId(null);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const messages = isTemporaryMode ? tempMessages : activeConversation?.messages || [];
  let lastAssistantId = null;
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role === 'assistant' && !messages[i].isErrorNotice) {
      lastAssistantId = messages[i].id;
      break;
    }
  }

  return (
    <div className="card chat-shell">
      {/* Collapsible Conversation History Sidebar */}
      <aside
        className={`chat-threads-panel ${showThreads ? 'open' : 'collapsed'}`}
        aria-label="Conversations"
      >
        <div className="chat-threads-header">
          <div style={{ display: 'flex', gap: 6 }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              style={{ flex: 1 }}
              onClick={handleNewChat}
              disabled={isCreatingConversation}
            >
              {isCreatingConversation ? (
                <Loader2 size={15} className="spin" />
              ) : (
                <Plus size={15} />
              )}
              New Chat
            </button>
            <button
              type="button"
              className={`btn btn-sm ${isTemporaryMode ? 'btn-primary' : 'btn-secondary'}`}
              onClick={handleToggleTemporaryMode}
              title="Toggle Temporary Chat Mode (not saved to history)"
              aria-pressed={isTemporaryMode}
            >
              <EyeOff size={14} />
            </button>
          </div>

          <label className="chat-search">
            <Search size={15} aria-hidden="true" />
            <input
              type="search"
              value={conversationSearch}
              onChange={(event) => setConversationSearch(event.target.value)}
              placeholder="Search chats, folders, text..."
              aria-label="Search conversations"
            />
          </label>

          {/* Pin / Star Quick Filter Tabs */}
          <div className="chat-filter-tabs" role="tablist" aria-label="Filter conversations">
            {[
              { id: 'all', label: 'All' },
              { id: 'pinned', label: 'Pinned' },
              { id: 'starred', label: 'Starred' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={threadFilter === tab.id}
                className={`chat-filter-tab ${threadFilter === tab.id ? 'active' : ''}`}
                onClick={() => setThreadFilter(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* Folder & Category Filters */}
          <div className="chat-org-filters">
            <select
              className="select chat-mini-select"
              value={folderFilter}
              onChange={(e) => setFolderFilter(e.target.value)}
              aria-label="Filter by folder"
            >
              <option value="ALL">All Folders</option>
              <option value="__unfiled__">Unfiled</option>
              {folderOptions.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
            <select
              className="select chat-mini-select"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              aria-label="Filter by category"
            >
              <option value="ALL">All Categories</option>
              {chatCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="chat-threads-list">
          {conversations.length === 0 ? (
            <div className="chat-threads-empty">
              <MessageSquare size={22} />
              <span>Your conversations will appear here.</span>
            </div>
          ) : visibleConversations.length === 0 ? (
            <div className="chat-threads-empty">
              <Search size={20} />
              <span>No conversations match your current filter.</span>
            </div>
          ) : (
            visibleConversations.map((conv) => {
              const isSelected = !isTemporaryMode && activeConversation?.id === conv.id;
              const isDraft = String(conv.id).startsWith('conv-draft-');
              const isEditing = renamingConvId === conv.id;

              return (
                <div
                  key={conv.id}
                  className={`chat-thread-item ${isSelected ? 'active' : ''}`}
                  onClick={() => handleSelectConversation(conv.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      handleSelectConversation(conv.id);
                    }
                  }}
                >
                  <div className="chat-thread-main">
                    {isEditing ? (
                      <input
                        type="text"
                        className="input"
                        style={{ padding: '4px 8px', fontSize: '0.8rem' }}
                        value={renameValue}
                        autoFocus
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => setRenameValue(e.target.value)}
                        onBlur={() => submitRename(conv.id)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            submitRename(conv.id);
                          } else if (e.key === 'Escape') {
                            setRenamingConvId(null);
                          }
                        }}
                      />
                    ) : (
                      <>
                        <div className="chat-thread-title" title={conv.title}>
                          {conv.pinned && (
                            <Pin
                              size={11}
                              style={{ marginRight: 5, color: 'var(--brand-indigo)' }}
                            />
                          )}
                          {conv.starred && (
                            <Star
                              size={11}
                              fill="#f59e0b"
                              color="#f59e0b"
                              style={{ marginRight: 5 }}
                            />
                          )}
                          {conv.title}
                        </div>
                        <div className="chat-thread-meta">
                          <span>{conv.documentName || 'All Documents'}</span>
                          {conv.folder && (
                            <>
                              <span>•</span>
                              <span>{conv.folder}</span>
                            </>
                          )}
                          <span>•</span>
                          <span>{formatRelativeDate(conv.updatedAt)}</span>
                        </div>
                      </>
                    )}
                  </div>

                  {!isDraft && !isEditing && (
                    <div
                      className="chat-thread-actions"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        className="chat-thread-icon-btn"
                        title={conv.pinned ? 'Unpin chat' : 'Pin chat'}
                        aria-label={conv.pinned ? 'Unpin chat' : 'Pin chat'}
                        onClick={() => togglePinConversation(conv.id)}
                      >
                        <Pin
                          size={12}
                          color={conv.pinned ? 'var(--brand-indigo)' : undefined}
                        />
                      </button>
                      <button
                        type="button"
                        className="chat-thread-icon-btn"
                        title={conv.starred ? 'Remove favourite' : 'Favourite chat'}
                        aria-label={conv.starred ? 'Remove favourite' : 'Favourite chat'}
                        onClick={() => toggleStarConversation(conv.id)}
                      >
                        <Star
                          size={12}
                          color={conv.starred ? '#f59e0b' : undefined}
                          fill={conv.starred ? '#f59e0b' : 'none'}
                        />
                      </button>
                      <button
                        type="button"
                        className="chat-thread-icon-btn"
                        title="Rename chat"
                        aria-label="Rename chat"
                        onClick={(e) => startRename(conv, e)}
                      >
                        <Pencil size={12} />
                      </button>
                      <button
                        type="button"
                        className="chat-thread-icon-btn danger"
                        title="Delete chat"
                        aria-label="Delete chat"
                        onClick={() => {
                          if (convParam === conv.id) setSearchParams({});
                          deleteConversation(conv.id);
                        }}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* Main Chat Column */}
      <div className="chat-main-column">
        {/* Chat Toolbar */}
        <div className="chat-toolbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className="icon-btn"
              style={{ width: 34, height: 34 }}
              onClick={() => setShowThreads((prev) => !prev)}
              title={showThreads ? 'Hide conversations panel' : 'Show conversations panel'}
              aria-label="Toggle conversations panel"
            >
              <PanelLeft size={16} />
            </button>

            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <FileText size={15} color="var(--brand-indigo)" />
              <select
                className="select chat-toolbar-select"
                value={selectedDocId}
                onChange={(e) => handleScopeChange(e.target.value)}
                aria-label="Select document scope"
              >
                <option value="all">All Documents ({documents.length})</option>
                {documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.name} ({doc.type})
                  </option>
                ))}
              </select>
            </div>

            <select
              className="select chat-toolbar-select"
              value={activeModelOption?.id || ''}
              onChange={(e) => setSelectedModelId(e.target.value)}
              aria-label="Select AI model"
              title="Select AI Model"
            >
              {availableModels.map((m) => (
                <option key={m.id} value={m.id}>
                  Model: {m.label}
                </option>
              ))}
            </select>

            <select
              className="select chat-toolbar-select"
              value={selectedPromptId}
              onChange={(e) => setSelectedPromptId(e.target.value)}
              aria-label="Select prompt style"
              title="Select System Prompt Preset"
            >
              {promptPresets.map((p) => (
                <option key={p.id} value={p.id}>
                  Prompt: {p.name}
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
            {!isTemporaryMode && activeConversation && (
              <>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={openOrganizeModal}
                  title="Assign folder and category"
                >
                  <Folder size={13} />
                  {activeConversation.folder || activeConversation.category || 'Organize'}
                </button>

                <button
                  type="button"
                  className="icon-btn"
                  style={{ width: 32, height: 32 }}
                  onClick={() => togglePinConversation(activeConversation.id)}
                  title={activeConversation.pinned ? 'Unpin chat' : 'Pin chat'}
                >
                  <Pin
                    size={14}
                    color={activeConversation.pinned ? 'var(--brand-indigo)' : undefined}
                  />
                </button>

                <button
                  type="button"
                  className="icon-btn"
                  style={{ width: 32, height: 32 }}
                  onClick={() => toggleStarConversation(activeConversation.id)}
                  title={activeConversation.starred ? 'Remove favourite' : 'Favourite chat'}
                >
                  <Star
                    size={14}
                    color={activeConversation.starred ? '#f59e0b' : undefined}
                    fill={activeConversation.starred ? '#f59e0b' : 'none'}
                  />
                </button>
              </>
            )}

            <button
              type="button"
              className={`btn btn-sm ${isTemporaryMode ? 'btn-primary' : 'btn-secondary'}`}
              onClick={handleToggleTemporaryMode}
              title="Temporary chat mode (not saved to history)"
            >
              <EyeOff size={14} />
              {isTemporaryMode ? 'Exit Temp' : 'Temp Chat'}
            </button>

            <div style={{ position: 'relative' }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setExportMenuOpen((prev) => !prev)}
                disabled={messages.length === 0}
                title="Export conversation to PDF or TXT"
              >
                <Download size={14} />
                Export
              </button>
              {exportMenuOpen && (
                <div className="chat-export-dropdown" role="menu">
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => handleExport('pdf')}
                  >
                    Export as PDF (.pdf)
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => handleExport('txt')}
                  >
                    Export as Text (.txt)
                  </button>
                </div>
              )}
            </div>

            {messages.length > 0 && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setConfirmClearOpen(true)}
                disabled={isSending || isRegenerating}
                title="Clear conversation messages"
              >
                <RotateCcw size={14} />
                Clear
              </button>
            )}

            <Link to="/history" className="btn btn-secondary btn-sm">
              <History size={14} />
              History
            </Link>
          </div>
        </div>

        {/* Temporary Chat Mode Banner */}
        {isTemporaryMode && (
          <div className="chat-temp-banner" role="status">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <EyeOff size={15} />
              <span>
                <strong>Temporary Chat Mode:</strong> This conversation is private to your active tab and will not appear in Chat History.
              </span>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={handleToggleTemporaryMode}
            >
              Back to Saved Chats
            </button>
          </div>
        )}

        {/* Chat Messages Area */}
        <div className="chat-messages">
          {messages.length === 0 ? (
            <div className="chat-empty-state">
              <div className="chat-empty-icon">
                {isTemporaryMode ? <EyeOff size={26} /> : <BrainCircuit size={26} />}
              </div>
              <p className="chat-empty-eyebrow">
                {isTemporaryMode
                  ? 'Ephemeral private session'
                  : 'Your knowledge, in conversation'}
              </p>
              <h3 style={{ fontSize: '1.45rem', marginBottom: 8 }}>
                {isTemporaryMode
                  ? 'Start a temporary chat'
                  : 'What would you like to explore?'}
              </h3>
              <p className="chat-empty-description">
                Ask questions grounded in your uploaded documents, choose any model or
                prompt preset above, and export conversations to PDF or TXT anytime.
              </p>
              <div className="chat-starter-grid">
                {SUGGESTED_QUESTIONS.map((question) => (
                  <button
                    key={question}
                    type="button"
                    className="chat-starter-card"
                    disabled={isSending || isRegenerating || isCreatingConversation}
                    onClick={() => handleSend(question)}
                  >
                    <Sparkles size={15} />
                    <span>{question}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg) => {
              const isUser = msg.role === 'user';
              const isLatestAssistant = !isUser && msg.id === lastAssistantId;
              const isEditingThis = editingMsgId === msg.id;

              return (
                <div
                  key={msg.id}
                  className={`message-row ${isUser ? 'user' : 'assistant'}`}
                >
                  <div className={`message-avatar ${isUser ? 'user' : 'ai'}`}>
                    {isUser ? userInitials || 'U' : <Sparkles size={16} />}
                  </div>
                  <div style={{ minWidth: 0, flex: isEditingThis ? 1 : undefined }}>
                    <div className="message-bubble">
                      {!isUser && msg.isErrorNotice && (
                        <div className="demo-notice-tag">
                          <AlertCircle size={12} />
                          Backend Notice
                        </div>
                      )}

                      {isEditingThis ? (
                        <div className="message-edit-box">
                          <textarea
                            className="textarea"
                            rows={3}
                            value={editingMsgText}
                            onChange={(e) => setEditingMsgText(e.target.value)}
                            aria-label="Edit message"
                          />
                          <div className="message-edit-actions">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => setEditingMsgId(null)}
                            >
                              Cancel
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => submitEditMessage(msg, false)}
                            >
                              Save Only
                            </button>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={() => submitEditMessage(msg, true)}
                            >
                              Save &amp; Resend
                            </button>
                          </div>
                        </div>
                      ) : isUser ? (
                        <div style={{ whiteSpace: 'pre-wrap' }}>{msg.content}</div>
                      ) : (
                        <div role={msg.isErrorNotice ? 'alert' : undefined}>
                          <MarkdownRenderer
                            content={msg.content}
                            isStreaming={Boolean(msg.isStreaming)}
                          />
                        </div>
                      )}

                      {!isUser && Array.isArray(msg.sources) && msg.sources.length > 0 && (
                        <div className="message-sources">
                          {msg.sources.map((src, idx) => (
                            <button
                              key={`${src.chunk_id || idx}`}
                              type="button"
                              className="source-citation-pill interactive"
                              title="Click to inspect cited excerpt"
                              onClick={() => setSelectedCitation(src)}
                            >
                              <FileText size={11} />
                              {src.document_name}
                              {src.page_number ? ` • Page ${src.page_number}` : ''}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    <div
                      className="message-footer-row"
                      style={{
                        justifyContent: isUser ? 'flex-end' : 'space-between',
                      }}
                    >
                      <span className="message-meta" style={{ marginTop: 0 }}>
                        {isUser ? userProfile.name : msg.modelUsed || 'Knowly AI'} •{' '}
                        {formatTime(msg.timestamp) || 'Just now'}
                        {msg.editedAt ? ' • Edited' : ''}
                      </span>

                      <div className="message-actions">
                        {isUser && !isEditingThis && (
                          <button
                            type="button"
                            className="message-action-btn"
                            onClick={() => startEditMessage(msg)}
                            disabled={isSending || isRegenerating}
                            title="Edit message"
                          >
                            <Pencil size={12} />
                            Edit
                          </button>
                        )}

                        {!isUser && (
                          <>
                            <button
                              type="button"
                              className="message-action-btn"
                              onClick={() => handleCopyMessage(msg)}
                              title="Copy response"
                            >
                              {copiedMsgId === msg.id ? (
                                <Check size={12} />
                              ) : (
                                <Copy size={12} />
                              )}
                              {copiedMsgId === msg.id ? 'Copied' : 'Copy'}
                            </button>

                            {isLatestAssistant && isPersistedConv && (
                              <button
                                type="button"
                                className="message-action-btn"
                                onClick={handleRegenerate}
                                disabled={isSending || isRegenerating}
                                title="Regenerate response"
                              >
                                <RefreshCw
                                  size={12}
                                  className={isRegenerating ? 'spin' : ''}
                                />
                                Regenerate
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              );
            })
          )}

          {(isSending || isRegenerating) &&
            !messages.some((m) => m.isStreaming) && (
              <div className="message-row assistant" aria-live="polite">
                <div className="message-avatar ai">
                  <Sparkles size={16} />
                </div>
                <div className="message-bubble typing-bubble">
                  <div className="typing-dots" aria-label="Knowly AI is typing">
                    <span />
                    <span />
                    <span />
                  </div>
                  <span style={{ fontSize: '0.83rem', color: 'var(--text-muted)' }}>
                    {isRegenerating
                      ? 'Regenerating response...'
                      : 'Searching documents & streaming...'}
                  </span>
                </div>
              </div>
            )}
          <div ref={messagesEndRef} />
        </div>

        {/* Message Input Composer */}
        <div className="chat-composer">
          <textarea
            ref={textareaRef}
            className="textarea chat-textarea"
            rows={1}
            placeholder={
              isTemporaryMode
                ? 'Ask a temporary question (not saved)...'
                : 'Ask a question or follow-up... (Enter to send, Shift+Enter for new line)'
            }
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              e.target.style.height = 'auto';
              e.target.style.height = `${Math.min(e.target.scrollHeight, 140)}px`;
            }}
            onKeyDown={handleKeyDown}
            disabled={isSending || isRegenerating || isCreatingConversation}
            aria-label="Message Knowly AI"
          />
          {isSending ? (
            <button
              type="button"
              className="btn btn-danger-soft"
              onClick={handleStopStream}
              aria-label="Stop generating"
            >
              <Square size={15} />
              Stop
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => handleSend()}
              disabled={!input.trim() || isRegenerating || isCreatingConversation}
              aria-label="Send message"
            >
              <Send size={16} />
              Send
            </button>
          )}
        </div>
        <p className="chat-composer-hint">
          {activeModelOption ? `${activeModelOption.label} • ` : ''}
          Knowly AI cites your uploaded documents. Verify key details against sources.
        </p>
      </div>

      {/* Clear Conversation Confirmation Modal */}
      {confirmClearOpen && (
        <div
          className="modal-backdrop"
          onClick={() => setConfirmClearOpen(false)}
          role="dialog"
          aria-modal="true"
          aria-labelledby="clear-chat-title"
        >
          <div
            className="modal-panel"
            style={{ maxWidth: 420 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <h3 id="clear-chat-title" className="card-title">
                Clear conversation?
              </h3>
            </div>
            <div className="card-body">
              <p style={{ fontSize: '0.9rem', color: 'var(--text-secondary)', marginBottom: 18 }}>
                This will remove all messages from &ldquo;
                {isTemporaryMode ? 'Temporary Chat' : activeConversation?.title}
                &rdquo;. This action cannot be undone.
              </p>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setConfirmClearOpen(false)}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  className="btn btn-danger-soft btn-sm"
                  onClick={handleConfirmClear}
                >
                  Clear Conversation
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Folder & Category Organization Modal */}
      {organizeOpen && activeConversation && (
        <div
          className="modal-backdrop"
          onClick={() => setOrganizeOpen(false)}
          role="dialog"
          aria-modal="true"
          aria-labelledby="organize-chat-title"
        >
          <div
            className="modal-panel"
            style={{ maxWidth: 440 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <h3 id="organize-chat-title" className="card-title">
                <Folder size={17} color="var(--brand-indigo)" />
                Organize Conversation
              </h3>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setOrganizeOpen(false)}
                aria-label="Close modal"
              >
                <X size={16} />
              </button>
            </div>
            <form className="card-body" onSubmit={saveOrganization}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div>
                  <label
                    htmlFor="chat-folder-input"
                    style={{ display: 'block', fontSize: '0.84rem', fontWeight: 600, marginBottom: 6 }}
                  >
                    Folder
                  </label>
                  <input
                    id="chat-folder-input"
                    type="text"
                    className="input"
                    placeholder="e.g. Work, Research, Product, Study"
                    value={folderDraft}
                    onChange={(e) => setFolderDraft(e.target.value)}
                    list="knowly-folder-suggestions"
                  />
                  <datalist id="knowly-folder-suggestions">
                    {folderOptions.map((f) => (
                      <option key={f} value={f} />
                    ))}
                    <option value="Work" />
                    <option value="Research" />
                    <option value="Study" />
                    <option value="Personal" />
                  </datalist>
                </div>

                <div>
                  <label
                    htmlFor="chat-category-select"
                    style={{ display: 'block', fontSize: '0.84rem', fontWeight: 600, marginBottom: 6 }}
                  >
                    <Tag size={13} style={{ marginRight: 5 }} />
                    Category
                  </label>
                  <select
                    id="chat-category-select"
                    className="select"
                    value={categoryDraft}
                    onChange={(e) => setCategoryDraft(e.target.value)}
                  >
                    {chatCategories.map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 6 }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setOrganizeOpen(false)}
                  >
                    Cancel
                  </button>
                  <button type="submit" className="btn btn-primary btn-sm">
                    Save Organization
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Source Citation Inspector Modal */}
      {selectedCitation && (
        <div
          className="modal-backdrop"
          onClick={() => setSelectedCitation(null)}
          role="dialog"
          aria-modal="true"
          aria-labelledby="citation-modal-title"
        >
          <div
            className="modal-panel"
            style={{ maxWidth: 540 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <h3 id="citation-modal-title" className="card-title">
                <FileText size={17} color="var(--brand-indigo)" />
                Source Citation
              </h3>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setSelectedCitation(null)}
                aria-label="Close citation inspector"
              >
                <X size={16} />
              </button>
            </div>
            <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <strong style={{ fontSize: '0.95rem' }}>{selectedCitation.document_name}</strong>
                {selectedCitation.page_number && (
                  <span className="chat-meta-badge">Page/Sheet {selectedCitation.page_number}</span>
                )}
                {selectedCitation.section_title && (
                  <span className="chat-meta-badge">{selectedCitation.section_title}</span>
                )}
                {typeof selectedCitation.score === 'number' && (
                  <span className="chat-meta-badge">
                    {Math.round(selectedCitation.score * 100)}% match
                  </span>
                )}
              </div>

              <div
                style={{
                  padding: 14,
                  borderRadius: 12,
                  background: 'var(--bg-surface-hover)',
                  border: '1px solid var(--border-color)',
                  fontSize: '0.86rem',
                  lineHeight: 1.6,
                  whiteSpace: 'pre-wrap',
                }}
              >
                {selectedCitation.snippet || 'No preview excerpt available.'}
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, flexWrap: 'wrap' }}>
                {selectedCitation.document_id && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => {
                      handleScopeChange(selectedCitation.document_id);
                      setSelectedCitation(null);
                      showToast(`Scoped chat to ${selectedCitation.document_name}`);
                    }}
                  >
                    Filter Chat to This Document
                  </button>
                )}
                {selectedCitation.document_id && (
                  <Link
                    to={`/summarizer?docId=${selectedCitation.document_id}`}
                    className="btn btn-primary btn-sm"
                    onClick={() => setSelectedCitation(null)}
                  >
                    <Sparkles size={13} />
                    Summarize Document
                  </Link>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
