import { useEffect, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  Sparkles,
  FileText,
  Copy,
  Check,
  Info,
  MessageSquare,
  RotateCcw,
  RefreshCw,
  Loader2,
  AlertCircle,
  BookmarkCheck,
} from 'lucide-react';
import { useKnowly } from '../context/useKnowly';
import FileBadge from '../components/common/FileBadge';
import { formatFileSize } from '../data/demoData';

const LENGTH_OPTIONS = [
  { id: 'short', label: 'Short', hint: 'Quick 2–4 sentence executive summary' },
  { id: 'medium', label: 'Medium', hint: 'Key themes, outcomes & highlights' },
  { id: 'detailed', label: 'Detailed', hint: 'Comprehensive structured breakdown' },
];

function mapSummaryToOutput(res, fallbackDoc) {
  return {
    id: res.id,
    docId: res.document_id,
    docName: res.document_name || fallbackDoc?.name || 'Document',
    docType: fallbackDoc?.type || 'TXT',
    length: res.summary_type,
    text: res.summary_text,
    keyPoints: res.key_points || [],
    definitions: res.important_definitions || [],
    chapters: res.chapter_summaries || [],
    fromCache: Boolean(res.from_cache),
    generatedAt: (res.updated_at ? new Date(res.updated_at) : new Date()).toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
    }),
  };
}

export default function AISummarizer() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const {
    documents,
    aiStatus,
    createPersistedConversation,
    generateSummary,
    listDocumentSummaries,
    showToast,
  } = useKnowly();

  const [manualDocId, setManualDocId] = useState('');
  const [summaryLength, setSummaryLength] = useState('medium');
  const [savedSummaries, setSavedSummaries] = useState([]);
  const [generatedOutput, setGeneratedOutput] = useState(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [copied, setCopied] = useState(false);

  const paramDocId = searchParams.get('docId');
  const selectedDocId =
    (manualDocId && documents.some((d) => d.id === manualDocId) && manualDocId) ||
    (paramDocId && documents.some((d) => d.id === paramDocId) && paramDocId) ||
    documents[0]?.id ||
    '';

  const selectedDoc = documents.find((d) => d.id === selectedDocId) || null;

  useEffect(() => {
    if (!selectedDocId) return undefined;
    let active = true;

    listDocumentSummaries(selectedDocId)
      .then((items) => {
        if (!active) return;
        setSavedSummaries(items);
        if (items.length > 0) {
          const matching =
            items.find((s) => s.summary_type === summaryLength) || items[0];
          const docMeta = documents.find((d) => d.id === selectedDocId);
          setGeneratedOutput(mapSummaryToOutput({ ...matching, from_cache: true }, docMeta));
        } else {
          setGeneratedOutput(null);
        }
      })
      .catch(() => {
        if (active) {
          setSavedSummaries([]);
        }
      });

    return () => {
      active = false;
    };
  }, [selectedDocId, listDocumentSummaries, documents, summaryLength]);

  const handleGenerate = async (regenerate = false) => {
    if (!selectedDoc || isGenerating) return;
    setErrorMessage('');
    setIsGenerating(true);

    try {
      const res = await generateSummary({
        documentId: selectedDoc.id,
        summaryType: summaryLength,
        regenerate,
      });

      const mapped = mapSummaryToOutput(res, selectedDoc);
      setGeneratedOutput(mapped);
      setSavedSummaries((prev) => {
        const filtered = prev.filter((item) => item.id !== res.id);
        return [res, ...filtered];
      });

      showToast(
        res.from_cache
          ? 'Loaded saved summary'
          : regenerate
            ? 'Summary regenerated'
            : 'Summary generated and saved'
      );
    } catch (err) {
      const msg = err?.message || 'Unable to generate summary.';
      setErrorMessage(msg);
      showToast(msg, 'error');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleSelectSaved = (savedItem) => {
    setSummaryLength(savedItem.summary_type);
    setErrorMessage('');
    setGeneratedOutput(mapSummaryToOutput({ ...savedItem, from_cache: true }, selectedDoc));
  };

  const handleCopy = async () => {
    if (!generatedOutput?.text) return;
    try {
      await navigator.clipboard.writeText(generatedOutput.text);
      setCopied(true);
      showToast('Summary copied to clipboard');
      setTimeout(() => setCopied(false), 1800);
    } catch {
      showToast('Clipboard permission unavailable in this browser', 'error');
    }
  };

  const handleFollowUpInChat = async () => {
    if (!generatedOutput) return;
    const conversationId = await createPersistedConversation(generatedOutput.docId);
    if (conversationId) navigate(`/chat?convId=${conversationId}`);
  };

  return (
    <div className="summarizer-grid">
      {/* Left Configuration Panel */}
      <section className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Sparkles size={18} color="var(--brand-indigo)" />
            Summary Configuration
          </h3>
        </div>

        <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          <div>
            <label
              htmlFor="summarizer-doc-select"
              style={{ display: 'block', fontSize: '0.84rem', fontWeight: 600, marginBottom: 8 }}
            >
              1. Select Document
            </label>
            <select
              id="summarizer-doc-select"
              className="select"
              value={selectedDocId}
              onChange={(e) => {
                setManualDocId(e.target.value);
                setErrorMessage('');
              }}
              disabled={documents.length === 0 || isGenerating}
            >
              {documents.length === 0 ? (
                <option value="">No documents available</option>
              ) : (
                documents.map((doc) => (
                  <option key={doc.id} value={doc.id}>
                    {doc.name} ({doc.type})
                  </option>
                ))
              )}
            </select>

            {selectedDoc && (
              <div
                style={{
                  marginTop: 10,
                  padding: '10px 12px',
                  borderRadius: 10,
                  background: 'var(--bg-surface-subtle)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 8,
                  fontSize: '0.8rem',
                }}
              >
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: 'var(--text-secondary)' }}>
                  <FileText size={14} />
                  {formatFileSize(selectedDoc.sizeBytes)}
                </span>
                <FileBadge type={selectedDoc.type} />
              </div>
            )}
          </div>

          <div>
            <div style={{ fontSize: '0.84rem', fontWeight: 600, marginBottom: 8 }}>
              2. Summary Length
            </div>
            <div className="segmented-control" role="radiogroup" aria-label="Summary length">
              {LENGTH_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  className={`segment-btn ${summaryLength === opt.id ? 'active' : ''}`}
                  onClick={() => setSummaryLength(opt.id)}
                  disabled={isGenerating}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 8 }}>
              {LENGTH_OPTIONS.find((o) => o.id === summaryLength)?.hint}
            </p>
          </div>

          {savedSummaries.length > 0 && (
            <div>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 6,
                  fontSize: '0.8rem',
                  fontWeight: 600,
                  color: 'var(--text-secondary)',
                  marginBottom: 8,
                }}
              >
                <BookmarkCheck size={14} color="var(--brand-indigo)" />
                Saved Summaries ({savedSummaries.length})
              </div>
              <div className="filter-pills">
                {savedSummaries.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    className={`filter-pill ${generatedOutput?.id === item.id ? 'active' : ''}`}
                    onClick={() => handleSelectSaved(item)}
                  >
                    {item.summary_type.charAt(0).toUpperCase() + item.summary_type.slice(1)}
                  </button>
                ))}
              </div>
            </div>
          )}

          <button
            type="button"
            className="btn btn-primary"
            style={{ width: '100%' }}
            onClick={() => handleGenerate(false)}
            disabled={!selectedDoc || isGenerating}
          >
            {isGenerating ? (
              <Loader2 size={16} className="spin" />
            ) : (
              <Sparkles size={16} />
            )}
            {isGenerating ? 'Generating Summary...' : 'Generate Summary'}
          </button>

          {documents.length === 0 && (
            <button
              type="button"
              className="btn btn-secondary"
              style={{ width: '100%' }}
              onClick={() => navigate('/documents')}
            >
              Upload a Document First
            </button>
          )}
        </div>
      </section>

      {/* Right Summary Display Area */}
      <section className="card" style={{ minHeight: 420, display: 'flex', flexDirection: 'column' }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <h3 className="card-title">Summary Display</h3>
            {generatedOutput && <FileBadge type={generatedOutput.docType} />}
          </div>
          {generatedOutput && (
            <div style={{ display: 'flex', gap: 8 }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => handleGenerate(true)}
                disabled={isGenerating}
              >
                {isGenerating ? <Loader2 size={14} className="spin" /> : <RefreshCw size={14} />}
                Regenerate
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={handleCopy}
              >
                {copied ? <Check size={14} /> : <Copy size={14} />}
                {copied ? 'Copied' : 'Copy'}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => {
                  setGeneratedOutput(null);
                  setErrorMessage('');
                }}
              >
                <RotateCcw size={14} />
                Clear
              </button>
            </div>
          )}
        </div>

        <div className="card-body" style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>
          {aiStatus && !aiStatus.llm_configured && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                padding: '10px 14px',
                borderRadius: 10,
                background: 'var(--warning-bg)',
                color: 'var(--warning-text)',
                fontSize: '0.82rem',
                fontWeight: 500,
                marginBottom: 18,
              }}
            >
              <Info size={15} style={{ flexShrink: 0 }} />
              <span>
                Backend Connected: Configure <code>LLM_API_KEY</code> in{' '}
                <code>backend/.env</code> to run live AI summarization.
              </span>
            </div>
          )}

          {errorMessage && (
            <div className="auth-alert error" role="alert" style={{ marginBottom: 18 }}>
              <AlertCircle size={16} />
              <span>{errorMessage}</span>
            </div>
          )}

          {!generatedOutput ? (
            <div
              style={{
                margin: 'auto',
                textAlign: 'center',
                maxWidth: 420,
                padding: '32px 12px',
              }}
            >
              <div
                style={{
                  width: 52,
                  height: 52,
                  borderRadius: 14,
                  background: 'var(--brand-gradient-soft)',
                  color: 'var(--brand-indigo)',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  marginBottom: 12,
                }}
              >
                <Sparkles size={22} />
              </div>
              <h4 style={{ fontSize: '1.05rem', marginBottom: 6 }}>
                Ready to summarize a document
              </h4>
              <p style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                Select a document and summary length on the left, then click{' '}
                <strong>Generate Summary</strong> to create or load a persisted
                summary from the backend.
              </p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: 8,
                  paddingBottom: 12,
                  borderBottom: '1px solid var(--border-subtle)',
                  fontSize: '0.82rem',
                  color: 'var(--text-muted)',
                }}
              >
                <span>
                  Source: <strong style={{ color: 'var(--text-primary)' }}>{generatedOutput.docName}</strong>
                </span>
                <span>
                  Length: <strong style={{ color: 'var(--text-primary)', textTransform: 'capitalize' }}>{generatedOutput.length}</strong> • {generatedOutput.generatedAt}
                </span>
              </div>

              <div className="summary-prose">{generatedOutput.text}</div>

              {generatedOutput.keyPoints.length > 0 && (
                <div>
                  <h4 style={{ fontSize: '0.92rem', marginBottom: 8 }}>Key Points</h4>
                  <ul style={{ margin: 0, paddingLeft: 20, display: 'flex', flexDirection: 'column', gap: 6, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                    {generatedOutput.keyPoints.map((pt, idx) => (
                      <li key={idx}>{pt}</li>
                    ))}
                  </ul>
                </div>
              )}

              {generatedOutput.definitions.length > 0 && (
                <div>
                  <h4 style={{ fontSize: '0.92rem', marginBottom: 8 }}>Important Definitions</h4>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {generatedOutput.definitions.map((item, idx) => (
                      <div key={idx} style={{ padding: '8px 12px', borderRadius: 8, background: 'var(--bg-surface-subtle)', fontSize: '0.85rem' }}>
                        <strong>{item.term}:</strong> {item.definition}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {generatedOutput.chapters.length > 0 && (
                <div>
                  <h4 style={{ fontSize: '0.92rem', marginBottom: 8 }}>Section / Chapter Summaries</h4>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {generatedOutput.chapters.map((ch, idx) => (
                      <div key={idx} style={{ padding: '10px 12px', borderRadius: 8, border: '1px solid var(--border-subtle)', fontSize: '0.85rem' }}>
                        <div style={{ fontWeight: 700, marginBottom: 4 }}>{ch.chapter}</div>
                        <div style={{ color: 'var(--text-secondary)' }}>{ch.summary}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div style={{ paddingTop: 12 }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleFollowUpInChat}
                >
                  <MessageSquare size={14} />
                  Follow up in AI Chat
                </button>
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
