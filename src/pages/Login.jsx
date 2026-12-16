import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  LogIn,
  Mail,
  X,
} from 'lucide-react';
import AuthLayout from '../components/auth/AuthLayout';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';
import { forgotPasswordApi } from '../services/authApi';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, isAuthenticating, authNotice, clearAuthNotice } = useAuth();
  const { showToast } = useKnowly();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState('');

  // Forgot password modal state
  const [forgotOpen, setForgotOpen] = useState(false);
  const [forgotEmail, setForgotEmail] = useState('');
  const [forgotLoading, setForgotLoading] = useState(false);
  const [forgotError, setForgotError] = useState('');
  const [forgotMessage, setForgotMessage] = useState('');

  const redirectTarget = location.state?.from?.pathname
    ? `${location.state.from.pathname}${location.state.from.search || ''}`
    : '/';

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');
    setFieldErrors({});
    if (authNotice) clearAuthNotice();

    try {
      const result = await login({ email, password, rememberMe });
      showToast(`Welcome, ${result.user.full_name}!`);
      navigate(redirectTarget, { replace: true });
    } catch (err) {
      setFieldErrors(err?.fieldErrors || {});
      setFormError(err?.message || 'Sign in failed. Please check your credentials and try again.');
    }
  };

  const openForgotModal = () => {
    setForgotEmail(email.trim());
    setForgotError('');
    setForgotMessage('');
    setForgotOpen(true);
  };

  const handleForgotSubmit = async (e) => {
    e.preventDefault();
    setForgotError('');
    setForgotMessage('');

    const trimmed = forgotEmail.trim();
    if (!trimmed) {
      setForgotError('Please enter your account email address.');
      return;
    }
    if (!EMAIL_REGEX.test(trimmed)) {
      setForgotError('Please enter a valid email address.');
      return;
    }

    setForgotLoading(true);
    try {
      const res = await forgotPasswordApi(trimmed);
      setForgotMessage(res.message);
      showToast('Password reset request submitted');
    } catch (err) {
      setForgotError(err?.message || 'Unable to process reset request.');
    } finally {
      setForgotLoading(false);
    }
  };

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Sign in with your Knowly AI account to continue to your workspace."
    >
      {authNotice && (
        <div className="auth-alert info" role="status">
          <AlertCircle size={17} />
          <span>{authNotice}</span>
        </div>
      )}

      {formError && (
        <div className="auth-alert error" role="alert">
          <AlertCircle size={17} />
          <span>{formError}</span>
        </div>
      )}

      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        <div className="auth-field">
          <label htmlFor="login-email">Email Address</label>
          <div className="input-with-icon">
            <Mail size={16} className="input-icon" />
            <input
              id="login-email"
              type="email"
              autoComplete="email"
              className={`input ${fieldErrors.email ? 'input-error' : ''}`}
              placeholder="you@company.com"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (fieldErrors.email) {
                  setFieldErrors((prev) => ({ ...prev, email: '' }));
                }
                if (formError) setFormError('');
              }}
              aria-invalid={Boolean(fieldErrors.email)}
              disabled={isAuthenticating}
            />
          </div>
          {fieldErrors.email && (
            <span className="field-error-text">{fieldErrors.email}</span>
          )}
        </div>

        <div className="auth-field">
          <div className="auth-label-row">
            <label htmlFor="login-password">Password</label>
            <button
              type="button"
              className="auth-text-link"
              onClick={openForgotModal}
            >
              Forgot password?
            </button>
          </div>
          <div className="input-with-icon input-with-action">
            <Lock size={16} className="input-icon" />
            <input
              id="login-password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              className={`input ${fieldErrors.password ? 'input-error' : ''}`}
              placeholder="Enter your password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                if (fieldErrors.password) {
                  setFieldErrors((prev) => ({ ...prev, password: '' }));
                }
                if (formError) setFormError('');
              }}
              aria-invalid={Boolean(fieldErrors.password)}
              disabled={isAuthenticating}
            />
            <button
              type="button"
              className="password-toggle-btn"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              tabIndex={0}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {fieldErrors.password && (
            <span className="field-error-text">{fieldErrors.password}</span>
          )}
        </div>

        <div className="auth-options-row">
          <label className="auth-checkbox">
            <input
              type="checkbox"
              checked={rememberMe}
              onChange={(e) => setRememberMe(e.target.checked)}
              disabled={isAuthenticating}
            />
            <span>Remember me for 7 days</span>
          </label>
        </div>

        <button
          type="submit"
          className="btn btn-primary auth-submit-btn"
          disabled={isAuthenticating}
        >
          {isAuthenticating ? (
            <>
              <Loader2 size={17} className="spin" />
              Signing in...
            </>
          ) : (
            <>
              <LogIn size={17} />
              Sign In
            </>
          )}
        </button>

        <p
          style={{
            margin: '4px 0 0',
            textAlign: 'center',
            fontSize: '0.78rem',
            color: 'var(--text-secondary)',
          }}
        >
          Sign in with the email address and password for your Knowly AI account.
        </p>
      </form>

      <div className="auth-card-footer">
        <span>Don&apos;t have a Knowly AI account?</span>{' '}
        <Link to="/signup" className="auth-inline-link">
          Create an account
        </Link>
      </div>

      {forgotOpen && (
        <div
          className="modal-backdrop"
          onClick={() => setForgotOpen(false)}
          role="dialog"
          aria-modal="true"
          aria-labelledby="forgot-modal-title"
        >
          <div
            className="modal-panel"
            style={{ maxWidth: 440 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <h3 id="forgot-modal-title" className="card-title">
                Reset your password
              </h3>
              <button
                type="button"
                className="icon-btn"
                onClick={() => setForgotOpen(false)}
                aria-label="Close modal"
              >
                <X size={17} />
              </button>
            </div>
            <div className="card-body">
              <p
                style={{
                  fontSize: '0.88rem',
                  color: 'var(--text-secondary)',
                  marginBottom: 16,
                }}
              >
                Enter the email address associated with your Knowly AI account to
                request password reset instructions.
              </p>

              {forgotError && (
                <div className="auth-alert error" role="alert" style={{ marginBottom: 14 }}>
                  <AlertCircle size={16} />
                  <span>{forgotError}</span>
                </div>
              )}

              {forgotMessage && (
                <div className="auth-alert success" role="status" style={{ marginBottom: 14 }}>
                  <CheckCircle2 size={16} />
                  <span>{forgotMessage}</span>
                </div>
              )}

              <form onSubmit={handleForgotSubmit} className="auth-form" noValidate>
                <div className="auth-field">
                  <label htmlFor="forgot-email">Email Address</label>
                  <div className="input-with-icon">
                    <Mail size={16} className="input-icon" />
                    <input
                      id="forgot-email"
                      type="email"
                      className="input"
                      placeholder="you@company.com"
                      value={forgotEmail}
                      onChange={(e) => {
                        setForgotEmail(e.target.value);
                        if (forgotError) setForgotError('');
                      }}
                      disabled={forgotLoading}
                    />
                  </div>
                </div>

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setForgotOpen(false)}
                  >
                    Close
                  </button>
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm"
                    disabled={forgotLoading}
                  >
                    {forgotLoading ? (
                      <>
                        <Loader2 size={14} className="spin" />
                        Sending...
                      </>
                    ) : (
                      'Send Reset Instructions'
                    )}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}
    </AuthLayout>
  );
}
