import { useEffect, useState } from 'react';
import { Loader2, LogOut, Menu, Moon, Search, Sun, Sparkles } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/useAuth';
import { useKnowly } from '../../context/useKnowly';
import GlobalSearchModal from '../common/GlobalSearchModal';

const PAGE_TITLES = {
  '/': {
    title: 'Dashboard',
    subtitle: 'Overview of your personal knowledge workspace',
  },
  '/chat': {
    title: 'AI Chat',
    subtitle: 'Retrieval-augmented Q&A grounded in your uploaded documents',
  },
  '/documents': {
    title: 'My Documents',
    subtitle: 'Upload, analyze, compare, and organize PDF, DOCX, XLSX, CSV, and TXT files',
  },
  '/summarizer': {
    title: 'AI Summarizer',
    subtitle: 'Generate and manage structured short, medium, and detailed summaries',
  },
  '/history': {
    title: 'Chat History',
    subtitle: 'Search, pin, organize, export, and reopen previous knowledge sessions',
  },
  '/multimodal': {
    title: 'Multimodal Studio',
    subtitle: 'Image understanding, voice conversations, speech-to-text, TTS, and video analysis',
  },
  '/research': {
    title: 'AI Research & Search',
    subtitle: 'Web search, multi-website verification, report generation, and auto-export',
  },
  '/productivity': {
    title: 'AI Productivity Tools',
    subtitle: 'Coding, writing, emails, presentations, notes, translation, grammar, and study guides',
  },
  '/agents': {
    title: 'AI Agents',
    subtitle: 'Autonomous multi-step research, coding, document, and workflow agents',
  },
  '/memory': {
    title: 'AI Memory & Privacy',
    subtitle: 'Personal knowledge facts, preferences, and custom instructions',
  },
  '/admin': {
    title: 'Admin & Plans',
    subtitle: 'Subscriptions, token usage monitoring, user management, and cloud backups',
  },
  '/settings': {
    title: 'Settings',
    subtitle: 'Manage your profile, theme, and workspace preferences',
  },
};

export default function TopBar({ onOpenSidebar }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { user, logout, isAuthenticating } = useAuth();
  const { userProfile, preferences, updatePreferences, showToast } = useKnowly();
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const meta = PAGE_TITLES[pathname] || PAGE_TITLES['/'];

  const displayName = user?.full_name || userProfile.name;
  const displayEmail = user?.email || userProfile.email;

  const initials = displayName
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('');

  const toggleTheme = () => {
    updatePreferences({
      theme: preferences.theme === 'light' ? 'dark' : 'light',
    });
  };

  const handleLogout = async () => {
    await logout();
    showToast('You have been signed out.');
    navigate('/login', { replace: true });
  };

  return (
    <header className="topbar">
      <div className="topbar-left">
        <button
          type="button"
          className="mobile-menu-btn"
          onClick={onOpenSidebar}
          aria-label="Open navigation menu"
        >
          <Menu size={20} />
        </button>
        <div className="topbar-title-group">
          <h1>{meta.title}</h1>
          <p className="topbar-subtitle">{meta.subtitle}</p>
        </div>
      </div>

      <div className="topbar-right">
        <button
          type="button"
          className="btn btn-secondary btn-sm topbar-search-btn"
          onClick={() => setSearchOpen(true)}
          title="Global Search (Ctrl+K)"
          aria-label="Open global search"
        >
          <Search size={15} />
          <span className="topbar-search-label">Search</span>
        </button>

        <span className="demo-pill" title="Connected to FastAPI backend">
          <Sparkles size={13} />
          API Connected
        </span>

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
          {preferences.theme === 'light' ? (
            <Moon size={18} />
          ) : (
            <Sun size={18} />
          )}
        </button>

        <Link to="/settings" className="user-pill" title={`${displayName} (${displayEmail})`}>
          <span
            className="avatar"
            style={{ backgroundColor: userProfile.avatarColor }}
          >
            {initials || 'KA'}
          </span>
          <span className="user-pill-info">
            <span className="user-pill-name">{displayName}</span>
            <span className="user-pill-role">{displayEmail}</span>
          </span>
        </Link>

        <button
          type="button"
          className="btn btn-secondary btn-sm topbar-logout-btn"
          onClick={handleLogout}
          disabled={isAuthenticating}
          title="Sign out of Knowly AI"
          aria-label="Logout"
        >
          {isAuthenticating ? (
            <Loader2 size={15} className="spin" />
          ) : (
            <LogOut size={15} />
          )}
          <span className="topbar-logout-label">Logout</span>
        </button>
      </div>
      <GlobalSearchModal
        isOpen={searchOpen}
        onClose={() => setSearchOpen(false)}
      />
    </header>
  );
}
