const DEFAULT_PROD_BACKEND_URL = 'https://knowly-ai-7.onrender.com';

const configuredBaseUrl = (import.meta.env.VITE_API_BASE_URL || '').trim();
const isVercelHost =
  typeof window !== 'undefined' &&
  window.location.hostname.endsWith('.vercel.app');

/**
 * Resolve the API base URL:
 * 1. Explicit VITE_API_BASE_URL build variable (stripped of trailing slash)
 * 2. Production Render backend when hosted on Vercel without VITE_API_BASE_URL
 * 3. Empty string locally so Vite's /api dev proxy handles requests
 */
export const API_BASE_URL = (
  configuredBaseUrl || (isVercelHost ? DEFAULT_PROD_BACKEND_URL : '')
).replace(/\/$/, '');
