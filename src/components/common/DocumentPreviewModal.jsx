import { useEffect, useState } from 'react';
import { X, MessageSquare, Sparkles, Calendar, HardDrive, Loader2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import FileBadge from './FileBadge';
import { formatFileSize, formatRelativeDate } from '../../data/demoData';
import { useAuth } from '../../context/useAuth';
import { useKnowly } from '../../context/useKnowly';
import { getDocumentChunksApi } from '../../services/knowlyApi';

export default function DocumentPreviewModal({ document, onClose }) {
  const navigate = useNavigate();
  const { token, isDemoMode, handleSessionExpired } = useAuth();
  const { createPersistedConversation, getDocumentAnalysis } = useKnowly();
  const [chunks, setChunks] = useState([]);
  const [analysis, setAnalysis] = useState(null);
  const [isLoadingChunks, setIsLoadingChunks] = useState(false);

  const docId = document?.id || null;

  useEffect(() => {
    if (!docId || !token) return undefined;
    let active = true;
    const load = async () => {
      setIsLoadingChunks(true);
      try {
        if (isDemoMode || String(docId).startsWith('doc-')) {
          const demoAnalysis = await getDocumentAnalysis(docId);
          if (active) {
            setAnalysis(demoAnalysis);
            setChunks([]);
          }
          return;
        }
        const [chunkRes, analysisRes] = await Promise.all([
          getDocumentChunksApi(token, docId, handleSessionExpired).catch(() => ({ chunks: [] })),
          getDocumentAnalysis(docId).catch(() => null),
        ]);
        if (active) {
          setChunks(chunkRes.chunks || []);
          setAnalysis(analysisRes);
        }
      } catch {
        if (active) {
          setChunks([]);
          setAnalysis(null);
        }
      } finally {
        if (active) {
          setIsLoadingChunks(false);
        }
      }
    };
    load();
    return () => {
      active = false;
    };
  }, [docId, token, isDemoMode, handleSessionExpired, getDocumentAnalysis]);

  if (!document) return null;

  const previewText =
    chunks.length > 0
      ? chunks
          .map((c) =>
            c.page_number
              ? `[Page ${c.page_number}${c.section_title ? ` — ${c.section_title}` : ''}]\n${c.content}`
              : c.content
          )
          .join('\n\n---\n\n')
      : document.excerpt;

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div
        className="modal-panel"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={`Preview ${document.name}`}
      >
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
            <FileBadge type={document.type} />
            <h3
              style={{
                fontSize: '1.02rem',
                fontWeight: 700,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
            >
              {document.name}
            </h3>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close modal"
          >
            <X size={18} />
          </button>
        </div>

        <div className="card-body" style={{ overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              gap: 16,
              padding: '12px 14px',
              borderRadius: 12,
              background: 'var(--bg-surface-subtle)',
              fontSize: '0.82rem',
              color: 'var(--text-secondary)',
            }}
          >
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <HardDrive size={14} />
              {formatFileSize(document.sizeBytes)}
            </span>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              <Calendar size={14} />
              Uploaded {formatRelativeDate(document.uploadedAt)}
            </span>
            {document.category && <span>Category: {document.category}</span>}
            {document.processingStatus && (
              <span>Status: {document.processingStatus}</span>
            )}
            {analysis?.estimated_tokens > 0 && (
              <span>~{analysis.estimated_tokens} tokens</span>
            )}
          </div>

          {analysis && (analysis.sections?.length > 0 || analysis.top_keywords?.length > 0) && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {analysis.sections?.length > 0 && (
                <div>
                  <div style={{ fontSize: '0.74rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: 6 }}>
                    Detected Pages / Sheets / Sections
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {analysis.sections.slice(0, 10).map((sec) => (
                      <span key={sec} className="chat-meta-badge">
                        {sec}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {analysis.top_keywords?.length > 0 && (
                <div>
                  <div style={{ fontSize: '0.74rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--text-muted)', marginBottom: 6 }}>
                    Key Terms
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {analysis.top_keywords.slice(0, 10).map((kw) => (
                      <span key={kw} className="source-citation-pill">
                        {kw}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          <div>
            <div
              style={{
                fontSize: '0.78rem',
                fontWeight: 700,
                textTransform: 'uppercase',
                letterSpacing: '0.05em',
                color: 'var(--text-muted)',
                marginBottom: 8,
              }}
            >
              {chunks.length > 0
                ? `Extracted Document Content (${chunks.length} chunk${chunks.length === 1 ? '' : 's'})`
                : 'Document Metadata Preview'}
            </div>
            <div
              style={{
                padding: 16,
                borderRadius: 12,
                border: '1px solid var(--border-color)',
                background: 'var(--bg-surface-hover)',
                fontSize: '0.88rem',
                lineHeight: 1.65,
                color: 'var(--text-primary)',
                whiteSpace: 'pre-wrap',
                maxHeight: 260,
                overflowY: 'auto',
              }}
            >
              {isLoadingChunks ? (
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, color: 'var(--text-muted)' }}>
                  <Loader2 size={15} className="spin" />
                  Loading extracted document content...
                </span>
              ) : (
                previewText
              )}
            </div>
          </div>
        </div>

        <div
          style={{
            padding: '14px 22px',
            borderTop: '1px solid var(--border-subtle)',
            display: 'flex',
            justifyContent: 'flex-end',
            gap: 10,
            flexWrap: 'wrap',
          }}
        >
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              onClose();
              navigate(`/summarizer?docId=${document.id}`);
            }}
          >
            <Sparkles size={15} />
            Open in Summarizer
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={async () => {
              const conversationId = await createPersistedConversation(document.id);
              if (!conversationId) return;
              onClose();
              navigate(`/chat?convId=${conversationId}`);
            }}
          >
            <MessageSquare size={15} />
            Ask in AI Chat
          </button>
        </div>
      </div>
    </div>
  );
}
