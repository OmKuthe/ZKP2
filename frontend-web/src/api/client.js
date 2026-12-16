// frontend-web/src/api/client.js
import axios from 'axios';

// Backend runs at http://localhost:8000 by default.
// Set VITE_API_URL in .env.local to override (recommended).
const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

// Flip via .env: VITE_DEBUG_API=true to log every request.
const DEBUG_API = import.meta.env.VITE_DEBUG_API === 'true';

const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
});

// ─── Request interceptor — attaches JWT ──────────────────────────
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    if (DEBUG_API) {
      console.log(
        `→ ${config.method?.toUpperCase() || 'GET'} ${config.url}`,
        token ? '(token attached)' : '(no token)'
      );
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// ─── Response interceptor — 401 → login ──────────────────────────
api.interceptors.response.use(
  (response) => {
    if (DEBUG_API) {
      console.log(
        `← ${response.config.url} ${response.status}`
      );
    }
    return response;
  },
  (error) => {
    if (DEBUG_API) {
      console.log(
        `✗ ${error.config?.url} ${error.response?.status}`
      );
    }
    if (error.response?.status === 401) {
      localStorage.removeItem('token');
      localStorage.removeItem('role');
      window.location.href = '/manager/login';
    }
    return Promise.reject(error);
  }
);

// ─── Auth API helpers ────────────────────────────────────────────
export const authAPI = {
  login: (username, password) => api.post('/auth/login', { username, password }),
  logout: () => {
    localStorage.removeItem('token');
    localStorage.removeItem('role');
    window.location.href = '/manager/login';
  },
  isAuthenticated: () => !!localStorage.getItem('token'),
};

export default api;