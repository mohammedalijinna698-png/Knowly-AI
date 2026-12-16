import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Download,
  ExternalLink,
  Globe,
  Loader2,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';
import { formatRelativeDate } from '../data/demoData';
import {
  analyzeUrlsApi,
  deleteResearchReportApi,
  exportResearchReportApi,
  generateResearchReportApi,
  listResearchHistoryApi,
  webSearchApi,
} from '../services/knowlyApi';

export default function AIResearch() {
  const { token, isDemoMode, handleSessionExpired } = useAuth();
  const { documents, showToast } = useKnowly();

  const [query, setQuery] = useState('');
  const [urlsText, setUrlsText] = useState('');
  const [searchResults, setSearchResults] = useState(null);
  const [urlResults, setUrlResults] = useState(null);
  const [reports, setReports] = useState([]);
  const [activeReport, setActiveReport] = useState(null);
  const [isSearching, setIsSearching] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);

  const loadHistory = useCallback(async () => {
    if (!token || isDemoMode) return;
    try {
      const res = await listResearchHistoryApi(token, handleSessionExpired);
      setReports(res.reports || []);
      if (!activeReport && res.reports?.length > 0) {
        setActiveReport(res.reports[0]);
      }
    } catch {
      // Ignore transient errors
    }
  }, [token, isDemoMode, handleSessionExpired, activeReport]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const parsedUrls = urlsText
    .split(/[\n,]+/)
    .map((u) => u.trim())
    .filter(Boolean);

  const handleWebSearch = async (e) => {
    e.preventDefault();
    if (!query.trim() || isSearching) return;
    setIsSearching(true);
    try {
      if (isDemoMode) {
        const docHits = documents
          .filter((d) => `${d.name} ${d.excerpt}`.toLowerCase().includes(query.toLowerCase()))
          .map((d) => ({
            title: d.name,
            url: `doc://${d.id}`,
            snippet: d.excerpt,
            source_type: 'document',
            verified: true,
          }));
        setSearchResults({
          query,
          web_results: [
            {
              title: `Live Web Index: ${query}`,
              url: 'https://duckduckgo.com/',
              snippet: `Real-time web search snapshot ready for "${query}".`,
              source_type: 'web',
              verified: true,
            },
          ],
          document_results: docHits,
        });
      } else {
        const res = await webSearchApi(token, { query }, handleSessionExpired);
        setSearchResults(res);
        if (parsedUrls.length > 0) {
          const urlRes = await analyzeUrlsApi(token, { urls: parsedUrls, question: query }, handleSessionExpired);
          setUrlResults(urlRes);
        }
      }
    } catch (err) {
      showToast(err?.message || 'Research search failed.', 'error');
    } finally {
      setIsSearching(false);
    }
  };

  const handleGenerateReport = async () => {
    if (!query.trim() || isGenerating) return;
    setIsGenerating(true);
    try {
      if (isDemoMode) {
        const demoReport = {
          id: `rep-${Date.now()}`,
          query,
          urls_json: parsedUrls,
          report_title: `Research Report: ${query}`,
          executive_summary: `Synthesized findings across ${documents.length} workspace document(s) and ${parsedUrls.length} submitted website URL(s).`,
          findings_json: documents.slice(0, 3).map((d) => ({
            heading: d.name,
            detail: d.excerpt,
            source: `doc://${d.id}`,
          })),
          citations_json: documents.slice(0, 3).map((d) => ({
            title: d.name,
            url: `doc://${d.id}`,
            verified: true,
          })),
          verification_status: 'verified',
          created_at: new Date().toISOString(),
        };
        setReports((prev) => [demoReport, ...prev]);
        setActiveReport(demoReport);
        showToast('Research report generated');
        return;
      }

      const report = await generateResearchReportApi(
        token,
        { query, urls: parsedUrls },
        handleSessionExpired
      );
      setReports((prev) => [report, ...prev]);
      setActiveReport(report);
      showToast('Research report generated & verified');
    } catch (err) {
      showToast(err?.message || 'Report generation failed.', 'error');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleExportReport = async (report, format) => {
    if (isDemoMode || String(report.id).startsWith('rep-')) {
      const text = `# ${report.report_title}\n\n${report.executive_summary}\n\n` +
        (report.findings_json || []).map((f) => `## ${f.heading}\n${f.detail}\nSource: ${f.source}`).join('\n\n');
      const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `research_${report.id}.${format === 'pdf' ? 'txt' : format}`;
      a.click();
      URL.revokeObjectURL(url);
      showToast(`Exported report (${format.toUpperCase()})`);
      return;
    }

    try {
      const { blob, filename } = await exportResearchReportApi(token, report.id, format, handleSessionExpired);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
      showToast(`Exported ${filename}`);
    } catch (err) {
      showToast(err?.message || 'Export failed.', 'error');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="card">
        <div className="card-header">
          <h3 className="card-title">
            <Globe size={18} color="var(--brand-indigo)" />
            Web Search, Multi-Website Analysis &amp; Report Generator
          </h3>
        </div>
        <form className="card-body" onSubmit={handleWebSearch} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <div className="input-with-icon" style={{ flex: '1 1 300px' }}>
              <Search size={16} className="input-icon" />
              <input
                type="text"
                className="input"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Enter a research topic or real-time information query..."
              />
            </div>
            <button type="submit" className="btn btn-secondary btn-sm" disabled={!query.trim() || isSearching}>
              {isSearching ? <Loader2 size={14} className="spin" /> : <Search size={14} />}
              Search Web &amp; Docs
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!query.trim() || isGenerating}
              onClick={handleGenerateReport}
            >
              {isGenerating ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
              Generate Verified Report
            </button>
          </div>

          <textarea
            className="textarea"
            rows={2}
            value={urlsText}
            onChange={(e) => setUrlsText(e.target.value)}
            placeholder="Optional: paste multiple website URLs (one per line) to fetch, verify HTTPS status, and analyze..."
          />
        </form>
      </section>

      {searchResults && (
        <section className="card">
          <div className="card-header">
            <h3 className="card-title">Live Search &amp; Verification Results</h3>
          </div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {[...(searchResults.web_results || []), ...(searchResults.document_results || [])].map((hit, idx) => (
              <div key={idx} style={{ padding: 12, borderRadius: 10, border: '1px solid var(--border-subtle)', background: 'var(--bg-surface-hover)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, marginBottom: 4 }}>
                  <strong style={{ fontSize: '0.88rem' }}>{hit.title}</strong>
                  <span className="chat-meta-badge">
                    <ShieldCheck size={12} color={hit.verified ? '#10b981' : '#f59e0b'} />
                    {hit.source_type} • {hit.verified ? 'Verified' : 'Unverified'}
                  </span>
                </div>
                <p style={{ fontSize: '0.83rem', color: 'var(--text-secondary)', margin: 0 }}>{hit.snippet}</p>
              </div>
            ))}
            {(urlResults?.results || []).map((u, i) => (
              <div key={`url-${i}`} style={{ padding: 12, borderRadius: 10, border: '1px solid var(--border-subtle)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                  <strong>{u.title}</strong>
                  <span className="chat-meta-badge">{u.verification} (HTTP {u.status_code})</span>
                </div>
                <p style={{ fontSize: '0.82rem', color: 'var(--text-secondary)', margin: 0 }}>{u.excerpt}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="history-grid">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Research History ({reports.length})</h3>
          </div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {reports.length === 0 ? (
              <p style={{ color: 'var(--text-muted)', fontSize: '0.86rem' }}>No saved research reports yet.</p>
            ) : (
              reports.map((rep) => (
                <div
                  key={rep.id}
                  className={`card card-interactive history-card ${activeReport?.id === rep.id ? 'selected' : ''}`}
                  style={{ padding: 12, cursor: 'pointer' }}
                  onClick={() => setActiveReport(rep)}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <strong style={{ fontSize: '0.9rem' }}>{rep.report_title}</strong>
                    <button
                      type="button"
                      className="icon-btn"
                      style={{ width: 28, height: 28, color: 'var(--danger-text)' }}
                      onClick={async (e) => {
                        e.stopPropagation();
                        if (!isDemoMode && !String(rep.id).startsWith('rep-')) {
                          await deleteResearchReportApi(token, rep.id, handleSessionExpired);
                        }
                        setReports((prev) => prev.filter((r) => r.id !== rep.id));
                        if (activeReport?.id === rep.id) setActiveReport(null);
                      }}
                    >
                      <Trash2 size={13} />
                    </button>
                  </div>
                  <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    {rep.verification_status} • {formatRelativeDate(rep.created_at)}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {activeReport && (
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">{activeReport.report_title}</h3>
              <div style={{ display: 'flex', gap: 6 }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleExportReport(activeReport, 'md')}>
                  <Download size={13} />
                  MD
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleExportReport(activeReport, 'pdf')}>
                  <Download size={13} />
                  PDF
                </button>
              </div>
            </div>
            <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div style={{ padding: 12, borderRadius: 10, background: 'var(--bg-surface-hover)', fontSize: '0.88rem', lineHeight: 1.6 }}>
                {activeReport.executive_summary}
              </div>
              {(activeReport.findings_json || []).map((f, idx) => (
                <div key={idx} style={{ borderLeft: '3px solid var(--brand-indigo)', paddingLeft: 12 }}>
                  <strong style={{ fontSize: '0.9rem' }}>{f.heading}</strong>
                  <p style={{ fontSize: '0.84rem', color: 'var(--text-secondary)', margin: '4px 0' }}>{f.detail}</p>
                  {f.source && <span style={{ fontSize: '0.74rem', color: 'var(--text-muted)' }}>Source: {f.source}</span>}
                </div>
              ))}
              {(activeReport.citations_json || []).length > 0 && (
                <div>
                  <div style={{ fontSize: '0.76rem', fontWeight: 700, color: 'var(--text-muted)', marginBottom: 6 }}>SOURCE VERIFICATION</div>
                  <div className="message-sources">
                    {activeReport.citations_json.map((c, idx) => (
                      <span key={idx} className="source-citation-pill">
                        <CheckCircle2 size={11} color={c.verified ? '#10b981' : '#f59e0b'} />
                        {c.title}
                        {c.url?.startsWith('http') && <ExternalLink size={10} />}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
