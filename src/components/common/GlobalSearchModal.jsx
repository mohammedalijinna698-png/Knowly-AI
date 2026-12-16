import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  FileText,
  Loader2,
  MessageSquare,
  Search,
  Sparkles,
  X,
} from 'lucide-react';
import FileBadge from './FileBadge';
import { useKnowly } from '../../context/useKnowly';
import { formatRelativeDate } from '../../data/demoData';

const SEARCH_MODES = [
  { id: 'hybrid', label: 'Hybrid' },
  { id: 'keyword', label: 'Keyword' },
  { id: 'semantic', label: 'Semantic' },
];

export default function GlobalSearchModal({ isOpen, onClose }) {
  const navigate = useNavigate();
  const { searchDocuments, createPersistedConversation } = useKnowly();
  const inputRef = useRef(null);

  const [query, setQuery] = useState('');
  const [mode, setMode] = useState('hybrid');
  const [fileType, setFileType] = useState('ALL');
  const [results, setResults] = useState([]);
  const [hasSearched, setHasSearched] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  useEffect(() => {
    if (isOpen) {
      const timer = window.setTimeout(() => inputRef.current?.focus(), 40);
      return () => window.clearTimeout(timer);
    }
    return undefined;
  }, [isOpen]);

  if (!isOpen) return null;

  const executeSearch = async (nextQuery = query, nextMode = mode, nextType = fileType) => {
    const trimmed = nextQuery.trim();
    if (!trimmed) {
      setErrorMessage('Enter a search query to search across your documents.');
      return;
    }

    setErrorMessage('');
    setIsSearching(true);
    try {
      const res = await searchDocuments({
        q: trimmed,
        mode: nextMode,
        fileType: nextType,
        limit: 15,
      });
      setResults(res.results || []);
      setHasSearched(true);
    } catch (err) {
      setResults([]);
      setHasSearched(true);
      setErrorMessage(err?.message || 'Search failed. Please try again.');
    } finally {
      setIsSearching(false);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    executeSearch();
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-panel"
        style={{ maxWidth: 720 }}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label="Global document search"
      >
        <div className="card-header">
          <h3 className="card-title">
            <Search size={18} color="var(--brand-indigo)" />
            Global Knowledge Search
          </h3>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close search modal"
          >
            <X size={18} />
          </button>
        </div>

        <div
          className="card-body"
          style={{ display: 'flex', flexDirection: 'column', gap: 16, overflowY: 'auto' }}
        >
          <form onSubmit={handleSubmit} style={{ display: 'flex', gap: 10 }}>
            <div className="input-with-icon" style={{ flex: 1 }}>
              <Search size={16} className="input-icon" />
              <input
                ref={inputRef}
                id="global-search-input"
                type="text"
                className="input"
                placeholder="Search filenames, document content, or concepts..."
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  if (errorMessage) setErrorMessage('');
                }}
              />
            </div>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={isSearching || !query.trim()}
            >
              {isSearching ? <Loader2 size={16} className="spin" /> : <Search size={16} />}
              {isSearching ? 'Searching...' : 'Search'}
            </button>
          </form>

          <div className="toolbar-row">
            <div className="filter-pills" role="group" aria-label="Search mode">
              {SEARCH_MODES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  className={`filter-pill ${mode === m.id ? 'active' : ''}`}
                  onClick={() => {
                    setMode(m.id);
                    if (query.trim()) {
                      executeSearch(query, m.id, fileType);
                    }
                  }}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <div className="filter-pills" role="group" aria-label="Filter search by file type">
              {['ALL', 'PDF', 'DOCX', 'XLSX', 'CSV', 'TXT'].map((type) => (
                <button
                  key={type}
                  type="button"
                  className={`filter-pill ${fileType === type ? 'active' : ''}`}
                  onClick={() => {
                    setFileType(type);
                    if (query.trim()) {
                      executeSearch(query, mode, type);
                    }
                  }}
                >
                  {type === 'ALL' ? 'All Types' : type}
                </button>
              ))}
            </div>
          </div>

          {errorMessage && (
            <div className="auth-alert error" role="alert" style={{ marginBottom: 0 }}>
              <AlertCircle size={16} />
              <span>{errorMessage}</span>
            </div>
          )}

          {isSearching ? (
            <div style={{ textAlign: 'center', padding: '32px 12px', color: 'var(--text-muted)' }}>
              <Loader2 size={24} className="spin" style={{ marginBottom: 8 }} />
              <p style={{ fontSize: '0.88rem' }}>
                Running {mode} search across your uploaded documents...
              </p>
            </div>
          ) : !hasSearched ? (
            <div style={{ textAlign: 'center', padding: '28px 12px', color: 'var(--text-muted)' }}>
              <FileText size={30} style={{ marginBottom: 8, opacity: 0.7 }} />
              <p style={{ fontSize: '0.88rem' }}>
                Search across filenames, extracted text chunks, and vector embeddings
                using <strong>Hybrid</strong>, <strong>Keyword</strong>, or{' '}
                <strong>Semantic</strong> mode.
              </p>
            </div>
          ) : results.length === 0 && !errorMessage ? (
            <div style={{ textAlign: 'center', padding: '28px 12px', color: 'var(--text-muted)' }}>
              <p style={{ fontSize: '0.9rem' }}>
                No matching documents or content found for &ldquo;{query}&rdquo;.
              </p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {results.map((hit, idx) => (
                <div
                  key={`${hit.document_id}-${hit.chunk_id || idx}`}
                  style={{
                    padding: '13px 15px',
                    borderRadius: 12,
                    border: '1px solid var(--border-color)',
                    background: 'var(--bg-surface-hover)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 8,
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 10,
                      flexWrap: 'wrap',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
                      <FileBadge type={hit.file_type} />
                      <strong style={{ fontSize: '0.92rem' }}>{hit.document_name}</strong>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                      <span
                        style={{
                          padding: '2px 8px',
                          borderRadius: 999,
                          background: 'var(--brand-gradient-soft)',
                          color: 'var(--brand-indigo)',
                          fontWeight: 600,
                          textTransform: 'capitalize',
                        }}
                      >
                        {hit.match_type}
                      </span>
                      {hit.page_number && <span>Page {hit.page_number}</span>}
                      <span>{Math.round((hit.score || 0) * 100)}% match</span>
                      <span>•</span>
                      <span>{formatRelativeDate(hit.uploaded_at)}</span>
                    </div>
                  </div>

                  <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                    {hit.snippet}
                  </p>

                  <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => {
                        onClose();
                        navigate(`/summarizer?docId=${hit.document_id}`);
                      }}
                    >
                      <Sparkles size={13} />
                      Summarize
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={async () => {
                        const conversationId = await createPersistedConversation(
                          hit.document_id
                        );
                        if (!conversationId) return;
                        onClose();
                        navigate(`/chat?convId=${conversationId}`);
                      }}
                    >
                      <MessageSquare size={13} />
                      Ask AI
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
