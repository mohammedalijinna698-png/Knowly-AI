import { BrainCircuit, FileText, Moon, ShieldCheck, Sparkles, Sun } from 'lucide-react';
import { useKnowly } from '../../context/useKnowly';

const HIGHLIGHTS = [
  {
    icon: FileText,
    title: 'Unified Knowledge Hub',
    desc: 'Upload, organize, and search PDF, DOCX, and TXT sources in one workspace.',
  },
  {
    icon: Sparkles,
    title: 'AI Chat & Summarization',
    desc: 'Switch seamlessly between deep Q&A threads and structured document summaries.',
  },
  {
    icon: ShieldCheck,
    title: 'Secure Workspace Access',
    desc: 'Protected with Argon2 password hashing and signed JWT session tokens.',
  },
];

export default function AuthLayout({ title, subtitle, children }) {
  const { preferences, updatePreferences } = useKnowly();

  const toggleTheme = () => {
    updatePreferences({
      theme: preferences.theme === 'light' ? 'dark' : 'light',
    });
  };

  return (
    <div className="auth-shell">
      <aside className="auth-brand-panel" aria-label="Knowly AI overview">
        <div className="auth-brand-top">
          <div className="brand-mark">
            <div className="brand-icon">
              <BrainCircuit size={22} />
            </div>
            <div>
              <span className="brand-name">Knowly AI</span>
              <span className="brand-tag">Knowledge Studio</span>
            </div>
          </div>
        </div>

        <div className="auth-brand-body">
          <div className="auth-eyebrow">
            <Sparkles size={13} />
            Personal Knowledge Assistant
          </div>
          <h1>Turn your documents into clear, searchable intelligence.</h1>
          <p className="auth-brand-lead">
            Sign in to access your Knowly AI dashboard, saved document library,
            and AI workspace sessions.
          </p>

          <div className="auth-highlights">
            {HIGHLIGHTS.map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.title} className="auth-highlight-item">
                  <div className="auth-highlight-icon">
                    <Icon size={17} />
                  </div>
                  <div>
                    <div className="auth-highlight-title">{item.title}</div>
                    <div className="auth-highlight-desc">{item.desc}</div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="auth-brand-footer">
          <span>Knowly AI SaaS Workspace</span>
          <span>•</span>
          <span>Encrypted Session Auth</span>
        </div>
      </aside>

      <main className="auth-main">
        <div className="auth-topbar">
          <div className="auth-mobile-brand">
            <div className="brand-icon" style={{ width: 32, height: 32 }}>
              <BrainCircuit size={18} />
            </div>
            <span className="auth-mobile-brand-name">Knowly AI</span>
          </div>

          <button
            type="button"
            className="icon-btn"
            onClick={toggleTheme}
            title={
              preferences.theme === 'light'
                ? 'Switch to Dark Navy theme'
                : 'Switch to Clean White theme'
            }
            aria-label="Toggle color theme"
          >
            {preferences.theme === 'light' ? <Moon size={18} /> : <Sun size={18} />}
          </button>
        </div>

        <div className="auth-card-wrap">
          <section className="card auth-card" aria-labelledby="auth-heading">
            <div className="auth-card-header">
              <h2 id="auth-heading">{title}</h2>
              <p>{subtitle}</p>
            </div>
            {children}
          </section>
        </div>
      </main>
    </div>
  );
}
