import { useCallback, useEffect, useMemo, useState } from 'react';
import { AuthContext } from './useAuth';
import {
  AuthApiError,
  getMeApi,
  loginApi,
  logoutApi,
  registerApi,
  updateMeApi,
} from '../services/authApi';

const TOKEN_STORAGE_KEY = 'knowly_ai_access_token';
const DEMO_USER_STORAGE_KEY = 'knowly_ai_demo_user';
const DEMO_TOKEN_PREFIX = 'knowly_demo_local_';
const EXPIRED_NOTICE = 'Your session has expired. Please sign in again.';

function isDemoToken(token) {
  return typeof token === 'string' && token.startsWith(DEMO_TOKEN_PREFIX);
}

function getStoredToken() {
  try {
    return (
      localStorage.getItem(TOKEN_STORAGE_KEY) ||
      sessionStorage.getItem(TOKEN_STORAGE_KEY) ||
      null
    );
  } catch {
    return null;
  }
}

function saveStoredToken(token, rememberMe) {
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    const storage = rememberMe ? localStorage : sessionStorage;
    storage.setItem(TOKEN_STORAGE_KEY, token);
    if (storage.getItem(TOKEN_STORAGE_KEY) !== token) {
      throw new Error('Stored token did not match the issued token.');
    }
  } catch {
    clearStoredToken();
    throw new AuthApiError(
      'Your sign-in succeeded, but this browser could not save the session. Enable browser storage and try again.',
      { code: 'TOKEN_STORAGE_ERROR' }
    );
  }
}

function clearStoredToken() {
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(DEMO_USER_STORAGE_KEY);
    sessionStorage.removeItem(DEMO_USER_STORAGE_KEY);
  } catch {
    // Ignore browser storage errors
  }
}

function decodeJwtPayload(token) {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), '=');
    return JSON.parse(atob(padded));
  } catch {
    return null;
  }
}

function getTokenExpiryMs(token) {
  const payload = decodeJwtPayload(token);
  if (!payload || typeof payload.exp !== 'number') return null;
  return payload.exp * 1000;
}

function isTokenExpired(token) {
  const expiryMs = getTokenExpiryMs(token);
  if (expiryMs === null) return false;
  return Date.now() >= expiryMs;
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => getStoredToken());
  const [user, setUser] = useState(null);
  const [isCheckingAuth, setIsCheckingAuth] = useState(() => {
    const initialToken = getStoredToken();
    return Boolean(initialToken && !isDemoToken(initialToken));
  });
  const [isAuthenticating, setIsAuthenticating] = useState(false);
  const [authNotice, setAuthNotice] = useState(null);

  const handleSessionExpired = useCallback((message = EXPIRED_NOTICE) => {
    clearStoredToken();
    setToken(null);
    setUser(null);
    setAuthNotice(message);
  }, []);

  // Verify existing token on startup
  useEffect(() => {
    let active = true;
    const existingToken = getStoredToken();

    if (!existingToken) {
      return undefined;
    }

    if (isDemoToken(existingToken)) {
      const demoSessionTimer = window.setTimeout(() => {
        if (!active) return;
        clearStoredToken();
        setToken(null);
        setUser(null);
        setAuthNotice('This demo session cannot access the backend. Please sign in with your account.');
      }, 0);
      return () => {
        active = false;
        window.clearTimeout(demoSessionTimer);
      };
    }

    if (isTokenExpired(existingToken)) {
      const expiredTimer = window.setTimeout(() => {
        if (!active) return;
        clearStoredToken();
        setToken(null);
        setUser(null);
        setAuthNotice(EXPIRED_NOTICE);
        setIsCheckingAuth(false);
      }, 0);
      return () => {
        active = false;
        window.clearTimeout(expiredTimer);
      };
    }

    getMeApi(existingToken)
      .then((me) => {
        if (!active) return;
        setToken(existingToken);
        setUser(me);
        setAuthNotice(null);
      })
      .catch((err) => {
        if (!active) return;
        clearStoredToken();
        setToken(null);
        setUser(null);
        if (err instanceof AuthApiError && err.status === 401) {
          setAuthNotice(err.message || EXPIRED_NOTICE);
        } else {
          setAuthNotice(
            err?.message || 'Unable to verify your session. Please sign in again.'
          );
        }
      })
      .finally(() => {
        if (active) {
          setIsCheckingAuth(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  // Watch token expiration while session is active
  useEffect(() => {
    if (!token || !user) return undefined;

    const expiryMs = getTokenExpiryMs(token);
    if (expiryMs === null) return undefined;

    const remainingMs = expiryMs - Date.now();
    const timerDelay =
      remainingMs <= 0 ? 0 : Math.min(remainingMs + 250, 2147483647);
    const timerId = window.setTimeout(() => {
      if (isTokenExpired(token)) {
        handleSessionExpired();
      }
    }, timerDelay);

    const handleVisibilityOrFocus = () => {
      if (document.visibilityState === 'visible' && isTokenExpired(token)) {
        handleSessionExpired();
      }
    };

    window.addEventListener('focus', handleVisibilityOrFocus);
    document.addEventListener('visibilitychange', handleVisibilityOrFocus);

    return () => {
      window.clearTimeout(timerId);
      window.removeEventListener('focus', handleVisibilityOrFocus);
      document.removeEventListener('visibilitychange', handleVisibilityOrFocus);
    };
  }, [token, user, handleSessionExpired]);

  // Sync logout across browser tabs
  useEffect(() => {
    const onStorageChange = (event) => {
      if (event.key === TOKEN_STORAGE_KEY && !event.newValue && !getStoredToken()) {
        setToken(null);
        setUser(null);
      }
    };
    window.addEventListener('storage', onStorageChange);
    return () => window.removeEventListener('storage', onStorageChange);
  }, []);

  const login = useCallback(async ({ email, password, rememberMe = false }) => {
    setIsAuthenticating(true);
    setAuthNotice(null);
    const trimmedEmail = String(email || '').trim();

    try {
      const data = await loginApi({ email: trimmedEmail, password, rememberMe });
      if (
        !data?.access_token ||
        data.token_type?.toLowerCase() !== 'bearer' ||
        !data.user
      ) {
        throw new AuthApiError(
          'The server returned an invalid sign-in response. Please try again.',
          { status: 502, code: 'INVALID_AUTH_RESPONSE' }
        );
      }
      clearStoredToken();
      saveStoredToken(data.access_token, rememberMe);
      setToken(data.access_token);
      setUser(data.user);
      return data;
    } finally {
      setIsAuthenticating(false);
    }
  }, []);

  const register = useCallback(async ({ fullName, email, password }) => {
    setIsAuthenticating(true);
    setAuthNotice(null);
    try {
      const data = await registerApi({ fullName, email, password });
      clearStoredToken();
      saveStoredToken(data.access_token, false);
      setToken(data.access_token);
      setUser(data.user);
      return data;
    } finally {
      setIsAuthenticating(false);
    }
  }, []);

  const logout = useCallback(async () => {
    const activeToken = token || getStoredToken();
    setIsAuthenticating(true);
    try {
      if (activeToken && !isDemoToken(activeToken) && !isTokenExpired(activeToken)) {
        await logoutApi(activeToken);
      }
    } catch {
      // Clear local session even if server token was already expired or unreachable
    } finally {
      clearStoredToken();
      setToken(null);
      setUser(null);
      setAuthNotice(null);
      setIsAuthenticating(false);
    }
  }, [token]);

  const updateProfile = useCallback(
    async ({ fullName, role }) => {
      const activeToken = token || getStoredToken();
      if (!activeToken || isDemoToken(activeToken)) {
        handleSessionExpired(EXPIRED_NOTICE);
        throw new AuthApiError(EXPIRED_NOTICE, { status: 401 });
      }
      try {
        const updatedUser = await updateMeApi(activeToken, { fullName, role });
        setUser(updatedUser);
        return updatedUser;
      } catch (err) {
        if (err instanceof AuthApiError && err.status === 401) {
          handleSessionExpired(err.message || EXPIRED_NOTICE);
        }
        throw err;
      }
    },
    [token, user, handleSessionExpired]
  );

  const clearAuthNotice = useCallback(() => {
    setAuthNotice(null);
  }, []);

  const value = useMemo(
    () => ({
      user,
      token,
      isAuthenticated: Boolean(user && token),
      isDemoMode: isDemoToken(token),
      isCheckingAuth,
      isAuthenticating,
      authNotice,
      login,
      register,
      logout,
      updateProfile,
      clearAuthNotice,
      handleSessionExpired,
    }),
    [
      user,
      token,
      isCheckingAuth,
      isAuthenticating,
      authNotice,
      login,
      register,
      logout,
      updateProfile,
      clearAuthNotice,
      handleSessionExpired,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
