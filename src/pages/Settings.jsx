import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  User,
  Palette,
  Shield,
  Sun,
  Moon,
  RotateCcw,
  Save,
  LogOut,
  Loader2,
} from 'lucide-react';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';
import { formatFileSize } from '../data/demoData';

const AVATAR_COLORS = [
  '#4f46e5',
  '#2563eb',
  '#7c3aed',
  '#0f172a',
  '#0284c7',
  '#059669',
];

export default function Settings() {
  const navigate = useNavigate();
  const { user, logout, isAuthenticating } = useAuth();
  const {
    userProfile,
    updateUserProfile,
    preferences,
    updatePreferences,
    documents,
    totalStorageBytes,
    resetDemoData,
    showToast,
  } = useKnowly();

  const [draftProfile, setDraftProfile] = useState(null);
  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);

  const formState = draftProfile || userProfile;

  const updateFormField = (field, value) => {
    setDraftProfile((prev) => ({ ...(prev || userProfile), [field]: value }));
  };

  const initials = formState.name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join('');

  const handleProfileSave = async (e) => {
    e.preventDefault();
    if (!formState.name.trim() || !formState.email.trim()) {
      showToast('Name and email are required', 'error');
      return;
    }
    setIsSavingProfile(true);
    try {
      const ok = await updateUserProfile(formState);
      if (ok) {
        setDraftProfile(null);
      }
    } finally {
      setIsSavingProfile(false);
    }
  };

  return (
    <div className="settings-grid">
      {/* User Profile UI */}
      <section className="card">
        <div className="card-header">
          <h3 className="card-title">
            <User size={18} color="var(--brand-indigo)" />
            User Profile
          </h3>
        </div>
        <form className="card-body" onSubmit={handleProfileSave} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
            <div
              className="avatar"
              style={{
                width: 56,
                height: 56,
                fontSize: '1.15rem',
                backgroundColor: formState.avatarColor,
              }}
            >
              {initials || 'KA'}
            </div>
            <div>
              <div style={{ fontSize: '0.82rem', fontWeight: 600, marginBottom: 6 }}>
                Avatar Accent
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                {AVATAR_COLORS.map((color) => (
                  <button
                    key={color}
                    type="button"
                    aria-label={`Select color ${color}`}
                    onClick={() => updateFormField('avatarColor', color)}
                    style={{
                      width: 24,
                      height: 24,
                      borderRadius: '50%',
                      backgroundColor: color,
                      border:
                        formState.avatarColor === color
                          ? '3px solid var(--text-primary)'
                          : '2px solid transparent',
                      cursor: 'pointer',
                    }}
                  />
                ))}
              </div>
            </div>
          </div>

          <div>
            <label
              htmlFor="profile-name"
              style={{ display: 'block', fontSize: '0.83rem', fontWeight: 600, marginBottom: 6 }}
            >
              Full Name
            </label>
            <input
              id="profile-name"
              className="input"
              value={formState.name}
              onChange={(e) => updateFormField('name', e.target.value)}
            />
          </div>

          <div>
            <label
              htmlFor="profile-email"
              style={{ display: 'block', fontSize: '0.83rem', fontWeight: 600, marginBottom: 6 }}
            >
              Email Address
            </label>
            <input
              id="profile-email"
              type="email"
              className="input"
              value={formState.email}
              readOnly
              disabled
              title="Authenticated account email"
            />
          </div>

          <div>
            <label
              htmlFor="profile-role"
              style={{ display: 'block', fontSize: '0.83rem', fontWeight: 600, marginBottom: 6 }}
            >
              Role / Title
            </label>
            <input
              id="profile-role"
              className="input"
              value={formState.role}
              onChange={(e) => updateFormField('role', e.target.value)}
            />
          </div>

          <div>
            <label
              htmlFor="profile-bio"
              style={{ display: 'block', fontSize: '0.83rem', fontWeight: 600, marginBottom: 6 }}
            >
              Workspace Bio
            </label>
            <textarea
              id="profile-bio"
              className="textarea"
              rows={3}
              value={formState.bio}
              onChange={(e) => updateFormField('bio', e.target.value)}
            />
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
            <button type="submit" className="btn btn-primary" disabled={isSavingProfile}>
              {isSavingProfile ? (
                <Loader2 size={15} className="spin" />
              ) : (
                <Save size={15} />
              )}
              {isSavingProfile ? 'Saving...' : 'Save Profile'}
            </button>
          </div>
        </form>
      </section>

      {/* Theme & Account Settings Column */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
        {/* Theme Preference */}
        <section className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Palette size={18} color="var(--brand-purple)" />
              Theme Preference
            </h3>
          </div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div className="theme-options">
              <button
                type="button"
                className={`theme-choice ${preferences.theme === 'light' ? 'active' : ''}`}
                onClick={() => {
                  updatePreferences({ theme: 'light' });
                  showToast('Clean White theme enabled');
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, marginBottom: 4 }}>
                  <Sun size={16} color="#2563eb" />
                  Clean White
                </div>
                <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                  Crisp white workspace with dark navy sidebar
                </p>
              </button>

              <button
                type="button"
                className={`theme-choice ${preferences.theme === 'dark' ? 'active' : ''}`}
                onClick={() => {
                  updatePreferences({ theme: 'dark' });
                  showToast('Dark Navy theme enabled');
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, marginBottom: 4 }}>
                  <Moon size={16} color="#818cf8" />
                  Dark Navy
                </div>
                <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                  Deep navy low-glare studio mode
                </p>
              </button>
            </div>

            <div className="toggle-row">
              <div>
                <div style={{ fontSize: '0.88rem', fontWeight: 600 }}>Compact Layout</div>
                <div style={{ fontSize: '0.77rem', color: 'var(--text-muted)' }}>
                  Reduce page padding for higher information density
                </div>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={preferences.compactMode}
                className={`switch ${preferences.compactMode ? 'on' : ''}`}
                onClick={() =>
                  updatePreferences({ compactMode: !preferences.compactMode })
                }
              />
            </div>
          </div>
        </section>

        {/* Account Settings */}
        <section className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Shield size={18} color="var(--brand-blue)" />
              Account &amp; Workspace Settings
            </h3>
          </div>
          <div className="card-body">
            <div
              style={{
                padding: '12px 14px',
                borderRadius: 12,
                background: 'var(--bg-surface-subtle)',
                marginBottom: 14,
                fontSize: '0.84rem',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 12,
                flexWrap: 'wrap',
              }}
            >
              <div>
                <div style={{ fontWeight: 700, marginBottom: 2 }}>
                  Signed in as {user?.full_name || userProfile.name}
                </div>
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', marginBottom: 4 }}>
                  {user?.email || userProfile.email}
                </div>
                <div style={{ color: 'var(--text-muted)', fontSize: '0.77rem' }}>
                  {documents.length} documents • {formatFileSize(totalStorageBytes)}{' '}
                  metadata cached locally
                </div>
              </div>

              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={isAuthenticating}
                onClick={async () => {
                  await logout();
                  showToast('You have been signed out.');
                  navigate('/login', { replace: true });
                }}
              >
                <LogOut size={14} />
                Sign Out
              </button>
            </div>

            <div className="toggle-row">
              <div>
                <div style={{ fontSize: '0.88rem', fontWeight: 600 }}>
                  Auto-save Conversations Locally
                </div>
                <div style={{ fontSize: '0.77rem', color: 'var(--text-muted)' }}>
                  Persist demo chats in browser storage across refreshes
                </div>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={preferences.autoSaveChats}
                className={`switch ${preferences.autoSaveChats ? 'on' : ''}`}
                onClick={() =>
                  updatePreferences({ autoSaveChats: !preferences.autoSaveChats })
                }
              />
            </div>

            <div className="toggle-row">
              <div>
                <div style={{ fontSize: '0.88rem', fontWeight: 600 }}>
                  Weekly Knowledge Digest UI
                </div>
                <div style={{ fontSize: '0.77rem', color: 'var(--text-muted)' }}>
                  Preference placeholder for Step 2 notification backend
                </div>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={preferences.emailDigest}
                className={`switch ${preferences.emailDigest ? 'on' : ''}`}
                onClick={() =>
                  updatePreferences({ emailDigest: !preferences.emailDigest })
                }
              />
            </div>

            <div style={{ paddingTop: 16, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
              <div>
                <div style={{ fontSize: '0.86rem', fontWeight: 600 }}>
                  Reset Demo Workspace
                </div>
                <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>
                  Restore sample documents, chats, and default settings
                </div>
              </div>

              {!confirmReset ? (
                <button
                  type="button"
                  className="btn btn-danger-soft btn-sm"
                  onClick={() => setConfirmReset(true)}
                >
                  <RotateCcw size={14} />
                  Reset Demo
                </button>
              ) : (
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setConfirmReset(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="btn btn-danger-soft btn-sm"
                    onClick={() => {
                      resetDemoData();
                      setDraftProfile(null);
                      setConfirmReset(false);
                    }}
                  >
                    Confirm Reset
                  </button>
                </div>
              )}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
