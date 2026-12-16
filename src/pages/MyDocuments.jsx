import { useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  CheckCircle2,
  Eye,
  FileText,
  FolderOpen,
  GitCompare,
  Loader2,
  MessageSquare,
  Search,
  Sparkles,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react';
import { useKnowly } from '../context/useKnowly';
import FileBadge from '../components/common/FileBadge';
import DocumentPreviewModal from '../components/common/DocumentPreviewModal';
import { formatFileSize, formatRelativeDate } from '../data/demoData';

const ACCEPTED_EXTENSIONS = ['pdf', 'docx', 'xlsx', 'xlsm', 'csv', 'txt'];

function getFileExtension(filename) {
  const parts = filename.split('.');
  return parts.length > 1 ? parts.pop().toLowerCase() : '';
}

export default function MyDocuments() {
  const navigate = useNavigate();
  const {
    documents,
    uploadDocuments,
    deleteDocument,
    compareDocuments,
    createPersistedConversation,
    showToast,
  } = useKnowly();
  const fileInputRef = useRef(null);

  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState('newest');
  const [previewDoc, setPreviewDoc] = useState(null);

  // Multi-document comparison state
  const [compareSelection, setCompareSelection] = useState([]);
  const [compareFocus, setCompareFocus] = useState('');
  const [isComparing, setIsComparing] = useState(false);
  const [compareResult, setCompareResult] = useState(null);

  const processFiles = async (fileList) => {
    const incoming = Array.from(fileList || []);
    if (!incoming.length) return;

    const validFiles = [];
    const rejectedNames = [];

    for (const file of incoming) {
      const ext = getFileExtension(file.name);
      if (!ACCEPTED_EXTENSIONS.includes(ext)) {
        rejectedNames.push(file.name);
        continue;
      }
      validFiles.push(file);
    }

    if (rejectedNames.length > 0) {
      showToast(
        `Unsupported format (${rejectedNames.join(', ')}). Please upload PDF, DOCX, XLSX, CSV, or TXT files.`,
        'error'
      );
    }

    if (validFiles.length > 0) {
      setIsUploading(true);
      try {
        await uploadDocuments(validFiles, 'Uploaded');
      } finally {
        setIsUploading(false);
      }
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    processFiles(e.dataTransfer.files);
  };

  const toggleCompareDoc = (docId) => {
    setCompareSelection((prev) => {
      if (prev.includes(docId)) {
        return prev.filter((id) => id !== docId);
      }
      if (prev.length >= 5) {
        showToast('Select up to 5 documents to compare at once.', 'error');
        return prev;
      }
      return [...prev, docId];
    });
  };

  const handleRunCompare = async () => {
    if (compareSelection.length < 2 || isComparing) return;
    setIsComparing(true);
    try {
      const res = await compareDocuments(compareSelection, compareFocus);
      setCompareResult(res);
    } catch (err) {
      showToast(err?.message || 'Unable to compare selected documents.', 'error');
    } finally {
      setIsComparing(false);
    }
  };

  const filteredDocuments = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return documents
      .filter((doc) => {
        const matchesType = typeFilter === 'ALL' || doc.type === typeFilter;
        const matchesQuery =
          !query ||
          doc.name.toLowerCase().includes(query) ||
          (doc.category && doc.category.toLowerCase().includes(query));
        return matchesType && matchesQuery;
      })
      .sort((a, b) => {
        if (sortBy === 'name') return a.name.localeCompare(b.name);
        if (sortBy === 'size') return (b.sizeBytes || 0) - (a.sizeBytes || 0);
        return new Date(b.uploadedAt) - new Date(a.uploadedAt);
      });
  }, [documents, searchQuery, typeFilter, sortBy]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 22 }}>
      {/* Drag & Drop Multi-File Upload Area */}
      <section className="card">
        <div className="card-body">
          <div
            className={`dropzone ${isDragging ? 'dragging' : ''}`}
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".pdf,.docx,.xlsx,.xlsm,.csv,.txt"
              style={{ display: 'none' }}
              onChange={(e) => {
                processFiles(e.target.files);
                e.target.value = '';
              }}
            />
            <div className="dropzone-icon">
              <UploadCloud size={24} />
            </div>
            <h3 style={{ fontSize: '1.08rem', marginBottom: 6 }}>
              Drag &amp; drop multiple documents here, or click to browse
            </h3>
            <p
              style={{
                fontSize: '0.86rem',
                color: 'var(--text-secondary)',
                marginBottom: 14,
              }}
            >
              Supports <strong>PDF</strong>, <strong>DOCX</strong>,{' '}
              <strong>XLSX / CSV</strong>, and <strong>TXT</strong> files. Upload
              one or many files at once for extraction, analysis, and Q&amp;A.
            </p>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={isUploading}
              onClick={(e) => {
                e.stopPropagation();
                fileInputRef.current?.click();
              }}
            >
              {isUploading ? 'Uploading & Processing...' : 'Select Files'}
            </button>
          </div>
        </div>
      </section>

      {/* Search & Filter Bar */}
      <section className="card">
        <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="toolbar-row">
            <div className="input-with-icon" style={{ flex: '1 1 260px', maxWidth: 420 }}>
              <Search size={16} className="input-icon" />
              <input
                type="text"
                className="input"
                placeholder="Search documents by name or category..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
              <div className="filter-pills" role="group" aria-label="Filter by file type">
                {['ALL', 'PDF', 'DOCX', 'XLSX', 'CSV', 'TXT'].map((type) => (
                  <button
                    key={type}
                    type="button"
                    className={`filter-pill ${typeFilter === type ? 'active' : ''}`}
                    onClick={() => setTypeFilter(type)}
                  >
                    {type === 'ALL' ? 'All Types' : type}
                  </button>
                ))}
              </div>

              <select
                className="select"
                style={{ width: 'auto', minWidth: 145, padding: '8px 12px', fontSize: '0.84rem' }}
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                aria-label="Sort documents"
              >
                <option value="newest">Sort: Newest</option>
                <option value="name">Sort: Name (A–Z)</option>
                <option value="size">Sort: Largest Size</option>
              </select>
            </div>
          </div>

          {/* Document Comparison Selection Bar */}
          {documents.length >= 2 && (
            <div className="doc-compare-bar">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <GitCompare size={16} color="var(--brand-indigo)" />
                <span style={{ fontSize: '0.84rem', fontWeight: 600 }}>
                  Document Comparison:
                </span>
                <span style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                  {compareSelection.length === 0
                    ? 'Select 2 to 5 documents below to compare side by side.'
                    : `${compareSelection.length} selected`}
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                {compareSelection.length >= 1 && (
                  <>
                    <input
                      type="text"
                      className="input"
                      style={{ width: 210, padding: '6px 10px', fontSize: '0.8rem' }}
                      placeholder="Optional focus (e.g. pricing, specs)"
                      value={compareFocus}
                      onChange={(e) => setCompareFocus(e.target.value)}
                      aria-label="Comparison focus"
                    />
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setCompareSelection([])}
                    >
                      Clear
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={compareSelection.length < 2 || isComparing}
                      onClick={handleRunCompare}
                    >
                      {isComparing ? (
                        <Loader2 size={14} className="spin" />
                      ) : (
                        <GitCompare size={14} />
                      )}
                      {isComparing
                        ? 'Comparing...'
                        : `Compare (${compareSelection.length})`}
                    </button>
                  </>
                )}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Document Listing */}
      {filteredDocuments.length === 0 ? (
        <div className="card" style={{ padding: '48px 24px', textAlign: 'center' }}>
          <FolderOpen
            size={36}
            color="var(--text-muted)"
            style={{ marginBottom: 10 }}
          />
          <h3 style={{ marginBottom: 6 }}>No matching documents found</h3>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
            Try clearing your search filter or upload PDF, DOCX, XLSX, CSV, or TXT files above.
          </p>
        </div>
      ) : (
        <section className="docs-grid">
          {filteredDocuments.map((doc) => {
            const isChecked = compareSelection.includes(doc.id);

            return (
              <article
                key={doc.id}
                className={`card card-interactive doc-card ${
                  isChecked ? 'selected-compare' : ''
                }`}
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'flex-start',
                    gap: 10,
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <label
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        cursor: 'pointer',
                      }}
                      title="Select for document comparison"
                    >
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => toggleCompareDoc(doc.id)}
                        aria-label={`Select ${doc.name} for comparison`}
                      />
                    </label>
                    <div className="doc-icon-box">
                      <FileText size={20} />
                    </div>
                  </div>
                  <FileBadge type={doc.type} />
                </div>

                <div style={{ minWidth: 0 }}>
                  <h3
                    style={{
                      fontSize: '0.98rem',
                      fontWeight: 700,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                      marginBottom: 4,
                    }}
                    title={doc.name}
                  >
                    {doc.name}
                  </h3>
                  <div className="doc-meta">
                    <span>{formatFileSize(doc.sizeBytes)}</span>
                    <span>•</span>
                    <span>{formatRelativeDate(doc.uploadedAt)}</span>
                    {doc.category && (
                      <>
                        <span>•</span>
                        <span>{doc.category}</span>
                      </>
                    )}
                  </div>
                </div>

                <p
                  style={{
                    fontSize: '0.82rem',
                    color: 'var(--text-secondary)',
                    display: '-webkit-box',
                    WebkitLineClamp: 2,
                    WebkitBoxOrient: 'vertical',
                    overflow: 'hidden',
                    lineHeight: 1.5,
                    flex: 1,
                  }}
                >
                  {doc.excerpt}
                </p>

                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                    paddingTop: 12,
                    borderTop: '1px solid var(--border-subtle)',
                  }}
                >
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => setPreviewDoc(doc)}
                      title="Inspect analysis & extracted content"
                    >
                      <Eye size={14} />
                      Analyze
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => navigate(`/summarizer?docId=${doc.id}`)}
                      title="Open in AI Summarizer"
                    >
                      <Sparkles size={14} />
                      Summarize
                    </button>
                  </div>

                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      type="button"
                      className="icon-btn"
                      style={{ width: 32, height: 32 }}
                      onClick={async () => {
                        const conversationId = await createPersistedConversation(doc.id);
                        if (conversationId) navigate(`/chat?convId=${conversationId}`);
                      }}
                      title="Ask questions from this document"
                    >
                      <MessageSquare size={14} />
                    </button>
                    <button
                      type="button"
                      className="icon-btn"
                      style={{ width: 32, height: 32, color: 'var(--danger-text)' }}
                      onClick={() => {
                        setCompareSelection((prev) => prev.filter((id) => id !== doc.id));
                        deleteDocument(doc.id);
                      }}
                      title="Delete document"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </section>
      )}

      <DocumentPreviewModal
        document={previewDoc}
        onClose={() => setPreviewDoc(null)}
      />

      {/* Document Comparison Results Modal */}
      {compareResult && (
        <div
          className="modal-backdrop"
          onClick={() => setCompareResult(null)}
          role="dialog"
          aria-modal="true"
          aria-labelledby="compare-modal-title"
        >
          <div
            className="modal-panel"
            style={{ maxWidth: 760 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <h3 id="compare-modal-title" className="card-title">
                <GitCompare size={18} color="var(--brand-indigo)" />
                Document Comparison ({compareResult.documents?.length || 0} files)
              </h3>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setCompareResult(null)}
                aria-label="Close comparison modal"
              >
                <X size={18} />
              </button>
            </div>

            <div
              className="card-body"
              style={{
                display: 'flex',
                flexDirection: 'column',
                gap: 16,
                maxHeight: '72vh',
                overflowY: 'auto',
              }}
            >
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {(compareResult.documents || []).map((d) => (
                  <span key={d.id} className="chat-meta-badge">
                    <FileBadge type={d.type} />
                    {d.name}
                  </span>
                ))}
              </div>

              <div
                style={{
                  padding: 14,
                  borderRadius: 12,
                  background: 'var(--bg-surface-hover)',
                  border: '1px solid var(--border-subtle)',
                  fontSize: '0.9rem',
                  lineHeight: 1.6,
                }}
              >
                {compareResult.comparison_summary}
              </div>

              {compareResult.similarities?.length > 0 && (
                <div>
                  <h4 style={{ fontSize: '0.88rem', marginBottom: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
                    <CheckCircle2 size={15} color="#10b981" />
                    Similarities
                  </h4>
                  <ul className="md-list">
                    {compareResult.similarities.map((item, i) => (
                      <li key={`sim-${i}`} style={{ fontSize: '0.86rem' }}>
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {compareResult.differences?.length > 0 && (
                <div>
                  <h4 style={{ fontSize: '0.88rem', marginBottom: 8 }}>
                    Key Differences
                  </h4>
                  <ul className="md-list">
                    {compareResult.differences.map((item, i) => (
                      <li key={`diff-${i}`} style={{ fontSize: '0.86rem' }}>
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {compareResult.key_insights?.length > 0 && (
                <div>
                  <h4 style={{ fontSize: '0.88rem', marginBottom: 8 }}>
                    Key Takeaways
                  </h4>
                  <ul className="md-list">
                    {compareResult.key_insights.map((item, i) => (
                      <li key={`ins-${i}`} style={{ fontSize: '0.86rem' }}>
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {compareResult.citations?.length > 0 && (
                <div>
                  <h4 style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginBottom: 8, textTransform: 'uppercase' }}>
                    Source Citations
                  </h4>
                  <div className="message-sources">
                    {compareResult.citations.map((src, idx) => (
                      <span
                        key={`${src.chunk_id || idx}`}
                        className="source-citation-pill"
                        title={src.snippet}
                      >
                        <FileText size={11} />
                        {src.document_name}
                        {src.page_number ? ` • Page/Sheet ${src.page_number}` : ''}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
