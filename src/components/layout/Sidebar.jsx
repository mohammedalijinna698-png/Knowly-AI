import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  MessageSquare,
  FolderOpen,
  Sparkles,
  History,
  Settings,
  BrainCircuit,
  Image,
  Globe,
  Wrench,
  Bot,
  Brain,
  Crown,
  LogOut,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/useAuth';
import { useKnowly } from '../../context/useKnowly';

export default function Sidebar({ isOpen, onClose }) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { user, logout, isAuthenticating } = useAuth();
  const { documents, conversations, userProfile, showToast } = useKnowly();
  const activePath = pathname.replace(/\/+$/, '') || '/';

  const navItems = [
    { to: '/', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/chat', label: 'AI Chat', icon: MessageSquare },
    {
      to: '/documents',
      label: 'My Documents',
      icon: FolderOpen,
      badge: documents.length,
    },
    { to: '/summarizer', label: 'AI Summarizer', icon: Sparkles },
    { to: '/multimodal', label: 'Multimodal Studio', icon: Image },
    { to: '/research', label: 'AI Research', icon: Globe },
    { to: '/productivity', label: 'Productivity Tools', icon: Wrench },
    { to: '/agents', label: 'AI Agents', icon: Bot },
    { to: '/memory', label: 'Personal Memory', icon: Brain },
    { to: '/admin', label: 'Plans & Admin', icon: Crown },
    {
      to: '/history',
      label: 'Chat History',
      icon: History,
      badge: conversations.length,
    },
    { to: '/settings', label: 'Settings', icon: Settings },
  ];

  return (
    <>
      <div
        className={`sidebar-overlay ${isOpen ? 'open' : ''}`}
        onClick={onClose}
      />
      <aside className={`sidebar ${isOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
          <NavLink to="/" className="brand-mark" onClick={onClose}>
            <div className="brand-icon">
              <BrainCircuit size={20} />
            </div>
            <div>
              <span className="brand-name">Knowly AI</span>
              <span className="brand-tag">Knowledge Studio</span>
            </div>
          </NavLink>
          <button
            type="button"
            className="sidebar-close-btn"
            onClick={onClose}
            aria-label="Close navigation"
          >
            <X size={20} />
          </button>
        </div>

        <nav className="sidebar-nav" aria-label="Primary navigation">
          <div className="nav-section-label">Workspace</div>
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={onClose}
                className={`nav-link ${activePath === item.to ? 'active' : ''}`}
                end
              >
                <Icon size={18} />
                <span>{item.label}</span>
                {typeof item.badge === 'number' && (
                  <span className="nav-badge">{item.badge}</span>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="demo-status-card">
            <div className="demo-status-title">
              <span className="demo-dot" />
              Backend API Connected
            </div>
            <p className="demo-status-desc">
              Authenticated workspace synced with FastAPI &amp; SQLAlchemy database.
            </p>
          </div>

          <div className="sidebar-user-footer">
            <div className="sidebar-user-meta">
              <span className="sidebar-user-name">
                {user?.full_name || userProfile.name}
              </span>
              <span className="sidebar-user-email">
                {user?.email || userProfile.email}
              </span>
            </div>
            <button
              type="button"
              className="sidebar-logout-btn"
              disabled={isAuthenticating}
              onClick={async () => {
                await logout();
                showToast('You have been signed out.');
                onClose();
                navigate('/login', { replace: true });
              }}
              title="Sign out"
              aria-label="Sign out"
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>
    </>
  );
}
