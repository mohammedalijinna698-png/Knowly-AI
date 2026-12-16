import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowUpRight,
  Download,
  FileText,
  Folder,
  History,
  MessageSquare,
  Pencil,
  Pin,
  Search,
  Star,
  Tag,
  Trash2,
  X,
} from 'lucide-react';
import MarkdownRenderer from '../components/common/MarkdownRenderer';
import { useKnowly } from '../context/useKnowly';
import { formatRelativeDate, formatTime } from '../data/demoData';

export default function ChatHistory() {
  const navigate = useNavigate();
  const {
    conversations,
    chatCategories,
    setActiveConversationId,
    loadConversationDetail,
    renameConversation,
    togglePinConversation,
    toggleStarConversation,
    updateConversationMeta,
    exportConversation,
    deleteConversation,
  } = useKnowly();

  const [search, setSearch] = useState('');
  const [filterTab, setFilterTab] = useState('all'); // 'all' | 'pinned' | 'starred'
  const [folderFilter, setFolderFilter] = useState('ALL');
  const [categoryFilter, setCategoryFilter] = useState('ALL');
  const [selectedId, setSelectedId] = useState(conversations[0]?.id || null);

  const [organizeTarget, setOrganizeTarget] = useState(null);
  const [folderDraft, setFolderDraft] = useState('');
  const [categoryDraft, setCategoryDraft] = useState('General');

  const folderOptions = useMemo(() => {
    const set = new Set();
    conversations.forEach((c) => {
      if (c.folder && c.folder.trim()) set.add(c.folder.trim());
    });
    return Array.from(set).sort();
  }, [conversations]);

  const filteredConversations = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = conversations.filter((conv) => {
      if (filterTab === 'pinned' && !conv.pinned) return false;
      if (filterTab === 'starred' && !conv.starred) return false;
      if (folderFilter !== 'ALL') {
        if (folderFilter === '__unfiled__' && conv.folder) return false;
        if (folderFilter !== '__unfiled__' && (conv.folder || '') !== folderFilter) {
          return false;
        }
      }
      if (categoryFilter !== 'ALL' && (conv.category || 'General') !== categoryFilter) {
        return false;
      }
      if (!q) return true;
      const matchesTitle = conv.title.toLowerCase().includes(q);
      const matchesDoc = (conv.documentName || '').toLowerCase().includes(q);
      const matchesOrg =
        (conv.folder || '').toLowerCase().includes(q) ||
        (conv.category || '').toLowerCase().includes(q);
      const matchesMsg =
        (conv.lastMessagePreview || '').toLowerCase().includes(q) ||
        conv.messages.some((m) => m.content.toLowerCase().includes(q));
      return matchesTitle || matchesDoc || matchesOrg || matchesMsg;
    });
    return [...list].sort(
      (a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned))
    );
  }, [conversations, search, filterTab, folderFilter, categoryFilter]);

  const selectedConversation =
    filteredConversations.find((c) => c.id === selectedId) ||
    filteredConversations[0] ||
    null;

  useEffect(() => {
    if (selectedConversation && !selectedConversation.messagesLoaded) {
      loadConversationDetail(selectedConversation.id);
    }
  }, [selectedConversation, loadConversationDetail]);

  const openOrganizeModal = (conv, e) => {
    e?.stopPropagation();
    setOrganizeTarget(conv);
    setFolderDraft(conv.folder || '');
    setCategoryDraft(conv.category || 'General');
  };

  const handleSaveOrg = async (e) => {
    e.preventDefault();
    if (!organizeTarget) return;
    await updateConversationMeta(organizeTarget.id, {
      folder: folderDraft.trim(),
      category: categoryDraft,
    });
    setOrganizeTarget(null);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {/* Search & Filter */}
      <section className="card">
        <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="toolbar-row">
            <div className="input-with-icon" style={{ flex: '1 1 280px', maxWidth: 460 }}>
              <Search size={16} className="input-icon" />
              <input
                type="text"
                className="input"
                placeholder="Search conversations by title, folder, category, or message..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>

            <div className="filter-pills">
              <button
                type="button"
                className={`filter-pill ${filterTab === 'all' ? 'active' : ''}`}
                onClick={() => setFilterTab('all')}
              >
                All ({conversations.length})
              </button>
              <button
                type="button"
                className={`filter-pill ${filterTab === 'pinned' ? 'active' : ''}`}
                onClick={() => setFilterTab('pinned')}
              >
                Pinned ({conversations.filter((c) => c.pinned).length})
              </button>
              <button
                type="button"
                className={`filter-pill ${filterTab === 'starred' ? 'active' : ''}`}
                onClick={() => setFilterTab('starred')}
              >
                Starred ({conversations.filter((c) => c.starred).length})
              </button>
            </div>
          </div>

          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Folder size={14} color="var(--text-muted)" />
              <select
                className="select"
                style={{ width: 'auto', minWidth: 160, padding: '6px 10px', fontSize: '0.83rem' }}
                value={folderFilter}
                onChange={(e) => setFolderFilter(e.target.value)}
                aria-label="Filter conversations by folder"
              >
                <option value="ALL">All Folders</option>
                <option value="__unfiled__">Unfiled</option>
                {folderOptions.map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <Tag size={14} color="var(--text-muted)" />
              <select
                className="select"
                style={{ width: 'auto', minWidth: 160, padding: '6px 10px', fontSize: '0.83rem' }}
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Filter conversations by category"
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
        </div>
      </section>

      {filteredConversations.length === 0 ? (
        <div className="card" style={{ padding: '48px 24px', textAlign: 'center' }}>
          <History size={36} color="var(--text-muted)" style={{ marginBottom: 10 }} />
          <h3 style={{ marginBottom: 6 }}>No conversations found</h3>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem', marginBottom: 16 }}>
            Start a new session in AI Chat or clear your search and folder filters.
          </p>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => navigate('/chat')}
          >
            Go to AI Chat
          </button>
        </div>
      ) : (
        <section className="history-grid">
          {/* Conversation List */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {filteredConversations.map((conv) => {
              const lastMsg = conv.messages[conv.messages.length - 1];
              const isSelected = selectedConversation?.id === conv.id;

              return (
                <article
                  key={conv.id}
                  className={`card card-interactive history-card ${
                    isSelected ? 'selected' : ''
                  }`}
                  onClick={() => setSelectedId(conv.id)}
                >
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'flex-start',
                      gap: 12,
                      marginBottom: 8,
                    }}
                  >
                    <div style={{ minWidth: 0 }}>
                      <h3
                        style={{
                          fontSize: '0.98rem',
                          fontWeight: 700,
                          marginBottom: 4,
                          display: 'flex',
                          alignItems: 'center',
                          gap: 6,
                        }}
                      >
                        {conv.pinned && <Pin size={13} color="var(--brand-indigo)" />}
                        {conv.title}
                      </h3>
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          gap: 8,
                          flexWrap: 'wrap',
                          fontSize: '0.76rem',
                          color: 'var(--text-muted)',
                        }}
                      >
                        <span
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: 4,
                            color: 'var(--brand-indigo)',
                            fontWeight: 600,
                          }}
                        >
                          <FileText size={12} />
                          {conv.documentName || 'All Documents'}
                        </span>
                        {conv.folder && (
                          <span className="chat-meta-badge">
                            <Folder size={11} />
                            {conv.folder}
                          </span>
                        )}
                        <span className="chat-meta-badge">
                          <Tag size={11} />
                          {conv.category || 'General'}
                        </span>
                        <span>•</span>
                        <span>{conv.messageCount ?? conv.messages.length} messages</span>
                        <span>•</span>
                        <span>{formatRelativeDate(conv.updatedAt)}</span>
                      </div>
                    </div>

                    <div
                      style={{ display: 'flex', alignItems: 'center', gap: 4, flexWrap: 'wrap' }}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        className="icon-btn"
                        style={{ width: 30, height: 30 }}
                        onClick={() => togglePinConversation(conv.id)}
                        title={conv.pinned ? 'Unpin' : 'Pin conversation'}
                      >
                        <Pin
                          size={14}
                          color={conv.pinned ? 'var(--brand-indigo)' : 'var(--text-muted)'}
                        />
                      </button>
                      <button
                        type="button"
                        className="icon-btn"
                        style={{
                          width: 30,
                          height: 30,
                          color: conv.starred ? '#f59e0b' : 'var(--text-muted)',
                        }}
                        onClick={() => toggleStarConversation(conv.id)}
                        title={conv.starred ? 'Unstar' : 'Star conversation'}
                      >
                        <Star size={14} fill={conv.starred ? '#f59e0b' : 'none'} />
                      </button>
                      <button
                        type="button"
                        className="icon-btn"
                        style={{ width: 30, height: 30 }}
                        onClick={(e) => openOrganizeModal(conv, e)}
                        title="Assign folder & category"
                      >
                        <Folder size={14} />
                      </button>
                      <button
                        type="button"
                        className="icon-btn"
                        style={{ width: 30, height: 30 }}
                        onClick={() => {
                          const nextTitle = window.prompt('Rename conversation', conv.title);
                          if (nextTitle && nextTitle.trim()) {
                            renameConversation(conv.id, nextTitle);
                          }
                        }}
                        title="Rename conversation"
                      >
                        <Pencil size={13} />
                      </button>
                      <button
                        type="button"
                        className="icon-btn"
                        style={{
                          width: 30,
                          height: 30,
                          color: 'var(--danger-text)',
                        }}
                        onClick={() => deleteConversation(conv.id)}
                        title="Delete conversation"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>

                  <p
                    style={{
                      fontSize: '0.84rem',
                      color: 'var(--text-secondary)',
                      display: '-webkit-box',
                      WebkitLineClamp: 2,
                      WebkitBoxOrient: 'vertical',
                      overflow: 'hidden',
                      marginBottom: 12,
                    }}
                  >
                    {lastMsg
                      ? lastMsg.content
                      : conv.lastMessagePreview || 'No messages yet.'}
                  </p>

                  <div
                    style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}
                    onClick={(e) => e.stopPropagation()}
                  >
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => exportConversation(conv.id, 'txt', conv.messagesLoaded ? conv : null)}
                        title="Export transcript as TXT"
                      >
                        <Download size={13} />
                        TXT
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => exportConversation(conv.id, 'pdf', conv.messagesLoaded ? conv : null)}
                        title="Export transcript as PDF"
                      >
                        <Download size={13} />
                        PDF
                      </button>
                    </div>

                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        setActiveConversationId(conv.id);
                        navigate(`/chat?convId=${conv.id}`);
                      }}
                    >
                      Open in AI Chat
                      <ArrowUpRight size={14} />
                    </button>
                  </div>
                </article>
              );
            })}
          </div>

          {/* Open Conversation Preview Panel */}
          {selectedConversation && (
            <aside className="card" style={{ position: 'sticky', top: 92 }}>
              <div className="card-header">
                <div style={{ minWidth: 0 }}>
                  <h3
                    className="card-title"
                    style={{
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    <MessageSquare size={17} color="var(--brand-indigo)" />
                    Conversation Preview
                  </h3>
                </div>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => exportConversation(selectedConversation.id, 'pdf', selectedConversation)}
                    title="Export as PDF"
                  >
                    <Download size={13} />
                    PDF
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => {
                      setActiveConversationId(selectedConversation.id);
                      navigate(`/chat?convId=${selectedConversation.id}`);
                    }}
                  >
                    Open
                    <ArrowUpRight size={14} />
                  </button>
                </div>
              </div>

              <div
                className="card-body"
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 12,
                  maxHeight: 500,
                  overflowY: 'auto',
                }}
              >
                <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                  <strong style={{ color: 'var(--text-primary)' }}>
                    {selectedConversation.title}
                  </strong>
                  <div>
                    Scope: {selectedConversation.documentName} •{' '}
                    {selectedConversation.folder || 'Unfiled'} ({selectedConversation.category || 'General'})
                  </div>
                </div>

                {selectedConversation.messages.length === 0 ? (
                  <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)' }}>
                    This conversation has no messages yet.
                  </p>
                ) : (
                  selectedConversation.messages.map((m) => (
                    <div
                      key={m.id}
                      style={{
                        padding: '10px 12px',
                        borderRadius: 10,
                        background:
                          m.role === 'user'
                            ? 'var(--brand-gradient-soft)'
                            : 'var(--bg-surface-subtle)',
                        border: '1px solid var(--border-subtle)',
                        fontSize: '0.83rem',
                      }}
                    >
                      <div
                        style={{
                          fontWeight: 700,
                          fontSize: '0.75rem',
                          marginBottom: 4,
                          color:
                            m.role === 'user'
                              ? 'var(--brand-indigo)'
                              : 'var(--text-secondary)',
                        }}
                      >
                        {m.role === 'user' ? 'You' : m.modelUsed || 'Knowly AI'} •{' '}
                        {formatTime(m.timestamp)}
                        {m.editedAt ? ' • Edited' : ''}
                      </div>
                      {m.role === 'user' ? (
                        <div style={{ lineHeight: 1.5, whiteSpace: 'pre-wrap' }}>{m.content}</div>
                      ) : (
                        <MarkdownRenderer content={m.content} />
                      )}
                    </div>
                  ))
                )}
              </div>
            </aside>
          )}
        </section>
      )}

      {/* Organize Folder & Category Modal */}
      {organizeTarget && (
        <div
          className="modal-backdrop"
          onClick={() => setOrganizeTarget(null)}
          role="dialog"
          aria-modal="true"
          aria-labelledby="history-org-title"
        >
          <div
            className="modal-panel"
            style={{ maxWidth: 420 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <h3 id="history-org-title" className="card-title">
                <Folder size={17} color="var(--brand-indigo)" />
                Organize Conversation
              </h3>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setOrganizeTarget(null)}
                aria-label="Close modal"
              >
                <X size={16} />
              </button>
            </div>
            <form className="card-body" onSubmit={handleSaveOrg}>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div>
                  <label
                    htmlFor="hist-folder-input"
                    style={{ display: 'block', fontSize: '0.84rem', fontWeight: 600, marginBottom: 6 }}
                  >
                    Folder
                  </label>
                  <input
                    id="hist-folder-input"
                    type="text"
                    className="input"
                    placeholder="e.g. Work, Research, Study"
                    value={folderDraft}
                    onChange={(e) => setFolderDraft(e.target.value)}
                  />
                </div>
                <div>
                  <label
                    htmlFor="hist-category-select"
                    style={{ display: 'block', fontSize: '0.84rem', fontWeight: 600, marginBottom: 6 }}
                  >
                    Category
                  </label>
                  <select
                    id="hist-category-select"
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
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setOrganizeTarget(null)}
                  >
                    Cancel
                  </button>
                  <button type="submit" className="btn btn-primary btn-sm">
                    Save
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
