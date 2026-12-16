import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Check,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  User,
  UserPlus,
} from 'lucide-react';
import AuthLayout from '../components/auth/AuthLayout';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function SignUp() {
  const navigate = useNavigate();
  const { register, isAuthenticating } = useAuth();
  const { showToast } = useKnowly();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState('');

  const passwordChecks = useMemo(
    () => ({
      length: password.length >= 8,
      letter: /[A-Za-z]/.test(password),
      number: /\d/.test(password),
    }),
    [password]
  );

  const validateForm = () => {
    const errors = {};
    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();

    if (!trimmedName) {
      errors.fullName = 'Full name is required.';
    } else if (trimmedName.length < 2) {
      errors.fullName = 'Full name must be at least 2 characters.';
    }

    if (!trimmedEmail) {
      errors.email = 'Email address is required.';
    } else if (!EMAIL_REGEX.test(trimmedEmail)) {
      errors.email = 'Please enter a valid email address.';
    }

    if (!password) {
      errors.password = 'Password is required.';
    } else if (!passwordChecks.length) {
      errors.password = 'Password must be at least 8 characters long.';
    } else if (!passwordChecks.letter || !passwordChecks.number) {
      errors.password = 'Password must include at least one letter and one number.';
    }

    if (!confirmPassword) {
      errors.confirmPassword = 'Please confirm your password.';
    } else if (confirmPassword !== password) {
      errors.confirmPassword = 'Passwords do not match.';
    }

    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');

    if (!validateForm()) return;

    try {
      const result = await register({ fullName, email, password });
      showToast(`Account created! Welcome to Knowly AI, ${result.user.full_name}.`);
      navigate('/', { replace: true });
    } catch (err) {
      const msg = err?.message || 'Unable to create your account. Please try again.';
      setFormError(msg);
      if (err?.status === 409) {
        setFieldErrors((prev) => ({
          ...prev,
          email: msg,
        }));
      } else if (err?.fieldErrors && Object.keys(err.fieldErrors).length > 0) {
        setFieldErrors((prev) => ({ ...prev, ...err.fieldErrors }));
      }
      showToast(msg, 'error');
    }
  };

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Start organizing documents and AI knowledge workflows with Knowly AI."
    >
      {formError && (
        <div className="auth-alert error" role="alert">
          <AlertCircle size={17} />
          <span>{formError}</span>
        </div>
      )}

      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        <div className="auth-field">
          <label htmlFor="signup-name">Full Name</label>
          <div className="input-with-icon">
            <User size={16} className="input-icon" />
            <input
              id="signup-name"
              type="text"
              autoComplete="name"
              className={`input ${fieldErrors.fullName ? 'input-error' : ''}`}
              placeholder="Jane Doe"
              value={fullName}
              onChange={(e) => {
                setFullName(e.target.value);
                if (fieldErrors.fullName) {
                  setFieldErrors((prev) => ({ ...prev, fullName: '' }));
                }
                if (formError) setFormError('');
              }}
              aria-invalid={Boolean(fieldErrors.fullName)}
              disabled={isAuthenticating}
            />
          </div>
          {fieldErrors.fullName && (
            <span className="field-error-text">{fieldErrors.fullName}</span>
          )}
        </div>

        <div className="auth-field">
          <label htmlFor="signup-email">Email Address</label>
          <div className="input-with-icon">
            <Mail size={16} className="input-icon" />
            <input
              id="signup-email"
              type="email"
              autoComplete="email"
              className={`input ${fieldErrors.email ? 'input-error' : ''}`}
              placeholder="jane@company.com"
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
          <label htmlFor="signup-password">Password</label>
          <div className="input-with-icon input-with-action">
            <Lock size={16} className="input-icon" />
            <input
              id="signup-password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="new-password"
              className={`input ${fieldErrors.password ? 'input-error' : ''}`}
              placeholder="Create a strong password"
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
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {fieldErrors.password && (
            <span className="field-error-text">{fieldErrors.password}</span>
          )}

          <div className="password-rules" aria-label="Password requirements">
            <span className={`password-rule ${passwordChecks.length ? 'met' : ''}`}>
              <Check size={12} /> 8+ characters
            </span>
            <span className={`password-rule ${passwordChecks.letter ? 'met' : ''}`}>
              <Check size={12} /> 1 letter
            </span>
            <span className={`password-rule ${passwordChecks.number ? 'met' : ''}`}>
              <Check size={12} /> 1 number
            </span>
          </div>
        </div>

        <div className="auth-field">
          <label htmlFor="signup-confirm-password">Confirm Password</label>
          <div className="input-with-icon input-with-action">
            <Lock size={16} className="input-icon" />
            <input
              id="signup-confirm-password"
              type={showConfirmPassword ? 'text' : 'password'}
              autoComplete="new-password"
              className={`input ${fieldErrors.confirmPassword ? 'input-error' : ''}`}
              placeholder="Re-enter your password"
              value={confirmPassword}
              onChange={(e) => {
                setConfirmPassword(e.target.value);
                if (fieldErrors.confirmPassword) {
                  setFieldErrors((prev) => ({ ...prev, confirmPassword: '' }));
                }
                if (formError) setFormError('');
              }}
              aria-invalid={Boolean(fieldErrors.confirmPassword)}
              disabled={isAuthenticating}
            />
            <button
              type="button"
              className="password-toggle-btn"
              onClick={() => setShowConfirmPassword((prev) => !prev)}
              aria-label={
                showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'
              }
            >
              {showConfirmPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {fieldErrors.confirmPassword && (
            <span className="field-error-text">{fieldErrors.confirmPassword}</span>
          )}
        </div>

        <button
          type="submit"
          className="btn btn-primary auth-submit-btn"
          disabled={isAuthenticating}
        >
          {isAuthenticating ? (
            <>
              <Loader2 size={17} className="spin" />
              Creating account...
            </>
          ) : (
            <>
              <UserPlus size={17} />
              Create Account
            </>
          )}
        </button>
      </form>

      <div className="auth-card-footer">
        <span>Already have an account?</span>{' '}
        <Link to="/login" className="auth-inline-link">
          Sign in
        </Link>
      </div>
    </AuthLayout>
  );
}
