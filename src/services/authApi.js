const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

export class AuthApiError extends Error {
  constructor(message, { status = 0, code = 'UNKNOWN_ERROR', fieldErrors = {} } = {}) {
    super(message);
    this.name = 'AuthApiError';
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
  }
}

export function formatHttpFallbackError(status) {
  if (status === 501 || status === 405) {
    return `Authentication endpoint is not available on this server (HTTP ${status}). Check the configured FastAPI backend URL and open Knowly AI through Vite (npm run dev).`;
  }
  if (status === 502 || status === 503 || status === 504 || status === 500) {
    return `Unable to reach the Knowly AI backend server (HTTP ${status}). Please verify the configured FastAPI server is running.`;
  }
  return `Request failed with status ${status}.`;
}

function extractValidationDetails(data) {
  const fieldErrors = {};
  if (!Array.isArray(data?.errors) || data.errors.length === 0) {
    return { message: data?.detail || 'Request validation failed.', fieldErrors };
  }

  const messages = [];
  for (const err of data.errors) {
    const rawField = Array.isArray(err.loc) ? err.loc[err.loc.length - 1] : null;
    const cleanMsg = String(err.msg || 'Invalid value').replace(/^Value error,\s*/i, '');
    if (rawField && typeof rawField === 'string') {
      const mappedField =
        rawField === 'full_name' ? 'fullName' : rawField;
      fieldErrors[mappedField] = cleanMsg;
    }
    messages.push(cleanMsg);
  }

  return {
    message: messages[0] || data?.detail || 'Please check your input fields.',
    fieldErrors,
  };
}

async function request(path, options = {}) {
  const url = `${API_BASE_URL}${path}`;
  let response;

  try {
    response = await fetch(url, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });
  } catch {
    throw new AuthApiError(
      'Unable to connect to Knowly AI server. Please ensure the backend API is running.',
      { status: 0, code: 'NETWORK_ERROR' }
    );
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    if (response.status === 422 && data?.errors) {
      const { message, fieldErrors } = extractValidationDetails(data);
      throw new AuthApiError(message, {
        status: response.status,
        code: data.error_code || 'VALIDATION_ERROR',
        fieldErrors,
      });
    }

    throw new AuthApiError(
      data?.detail || formatHttpFallbackError(response.status),
      {
        status: response.status,
        code: data?.error_code || `HTTP_${response.status}`,
      }
    );
  }

  return data;
}

export function registerApi({ fullName, email, password }) {
  return request('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({
      full_name: fullName.trim(),
      email: email.trim().toLowerCase(),
      password,
    }),
  });
}

export function loginApi({ email, password, rememberMe = false }) {
  return request('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({
      email: email.trim().toLowerCase(),
      password,
      remember_me: Boolean(rememberMe),
    }),
  });
}

export function getMeApi(token) {
  return request('/api/auth/me', {
    method: 'GET',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
}

export function updateMeApi(token, { fullName, role }) {
  return request('/api/auth/me', {
    method: 'PUT',
    headers: {
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      full_name: fullName.trim(),
      role: role ? role.trim() : undefined,
    }),
  });
}

export function logoutApi(token) {
  return request('/api/auth/logout', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
}

export function forgotPasswordApi(email) {
  return request('/api/auth/forgot-password', {
    method: 'POST',
    body: JSON.stringify({
      email: email.trim().toLowerCase(),
    }),
  });
}
