import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  FileText,
  MessageSquare,
  Sparkles,
  Upload,
  HardDrive,
  ArrowRight,
  Clock,
  Eye,
  Settings as SettingsIcon,
  Trash2,
} from 'lucide-react';
import { useKnowly } from '../context/useKnowly';
import StatCard from '../components/common/StatCard';
import FileBadge from '../components/common/FileBadge';
import DocumentPreviewModal from '../components/common/DocumentPreviewModal';
import {
  formatFileSize,
  formatRelativeDate,
  formatTime,
} from '../data/demoData';

const ACTIVITY_ICONS = {
  upload: Upload,
  chat: MessageSquare,
  summary: Sparkles,
  settings: SettingsIcon,
  delete: Trash2,
};

export default function Dashboard() {
  const navigate = useNavigate();
  const {
    documents,
    totalQuestionsAsked,
    summariesGenerated,
    totalStorageBytes,
    activities,
    userProfile,
    createPersistedConversation,
  } = useKnowly();

  const [previewDoc, setPreviewDoc] = useState(null);
  const recentDocs = documents.slice(0, 4);
  const firstName = userProfile.name.split(' ')[0] || 'there';

  return (
    <div>
      {/* Welcome Section */}
      <section className="hero-banner">
        <div className="hero-content">
          <div className="hero-eyebrow">
            <Sparkles size={13} />
            Personal Knowledge Assistant • Connected Workspace
          </div>
          <h2>Welcome back, {firstName}</h2>
          <p>
            Manage your PDF, DOCX, and TXT knowledge sources, explore the
            interactive AI Chat &amp; Summarizer workspaces, and review your
            saved sessions in one clean SaaS hub.
          </p>
        </div>

        <div className="hero-actions">
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => navigate('/documents')}
          >
            <Upload size={16} />
            Upload Document
          </button>
          <button
            type="button"
            className="btn btn-hero-secondary"
            onClick={() => navigate('/chat')}
          >
            <MessageSquare size={16} />
            Ask Knowly AI
          </button>
          <button
            type="button"
            className="btn btn-hero-secondary"
            onClick={() => navigate('/summarizer')}
          >
            <Sparkles size={16} />
            Summarize
          </button>
        </div>
      </section>

      {/* KPI Stat Cards */}
      <section className="stats-grid">
        <StatCard
          label="Total Documents"
          value={documents.length}
          meta="PDF, DOCX & TXT sources"
          icon={FileText}
          accentBg="rgba(59, 130, 246, 0.14)"
          accentColor="#3b82f6"
        />
        <StatCard
          label="Questions Asked"
          value={totalQuestionsAsked}
          meta="Across saved conversations"
          icon={MessageSquare}
          accentBg="rgba(99, 102, 241, 0.14)"
          accentColor="#6366f1"
        />
        <StatCard
          label="Summaries Previewed"
          value={summariesGenerated}
          meta="Short, medium & detailed"
          icon={Sparkles}
          accentBg="rgba(124, 58, 237, 0.14)"
          accentColor="#7c3aed"
        />
        <StatCard
          label="Workspace Storage"
          value={formatFileSize(totalStorageBytes)}
          meta="Stored in PostgreSQL & uploads"
          icon={HardDrive}
          accentBg="rgba(14, 165, 233, 0.14)"
          accentColor="#0284c7"
        />
      </section>

      {/* Recent Documents & Recent Activity */}
      <section className="dashboard-grid">
        {/* Recent Documents */}
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <FileText size={18} color="var(--brand-indigo)" />
              Recent Documents
            </h3>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => navigate('/documents')}
            >
              View all
              <ArrowRight size={14} />
            </button>
          </div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {recentDocs.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '28px 12px', color: 'var(--text-muted)' }}>
                <p style={{ marginBottom: 12 }}>No documents in your workspace yet.</p>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => navigate('/documents')}
                >
                  Upload your first document
                </button>
              </div>
            ) : (
              recentDocs.map((doc) => (
                <div key={doc.id} className="doc-row">
                  <div className="doc-row-main">
                    <div className="doc-icon-box">
                      <FileText size={18} />
                    </div>
                    <div style={{ minWidth: 0 }}>
                      <div className="doc-name" title={doc.name}>
                        {doc.name}
                      </div>
                      <div className="doc-meta">
                        <FileBadge type={doc.type} />
                        <span>{formatFileSize(doc.sizeBytes)}</span>
                        <span>•</span>
                        <span>{formatRelativeDate(doc.uploadedAt)}</span>
                      </div>
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                    <button
                      type="button"
                      className="icon-btn"
                      title="Preview document"
                      onClick={() => setPreviewDoc(doc)}
                    >
                      <Eye size={15} />
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={async () => {
                        const conversationId = await createPersistedConversation(doc.id);
                        if (conversationId) navigate(`/chat?convId=${conversationId}`);
                      }}
                    >
                      Ask AI
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Recent Activity */}
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Clock size={18} color="var(--brand-purple)" />
              Recent Activity
            </h3>
            <span style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
              Session log
            </span>
          </div>
          <div className="card-body">
            <div className="activity-list">
              {activities.length === 0 ? (
                <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)', padding: '18px 0' }}>
                  No recent activity recorded yet. Upload a document to get started.
                </p>
              ) : (
                activities.slice(0, 6).map((act) => {
                  const Icon = ACTIVITY_ICONS[act.type] || Sparkles;
                  return (
                    <div key={act.id} className="activity-item">
                      <div className="activity-dot-wrap">
                        <Icon size={15} />
                      </div>
                      <div>
                        <div className="activity-text">{act.title}</div>
                        <div className="activity-time">
                          {formatRelativeDate(act.timestamp)}
                          {formatTime(act.timestamp)
                            ? ` at ${formatTime(act.timestamp)}`
                            : ''}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      </section>

      <DocumentPreviewModal
        document={previewDoc}
        onClose={() => setPreviewDoc(null)}
      />
    </div>
  );
}
