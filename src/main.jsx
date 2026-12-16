import { Component, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'

window.__KNOWLY_MOUNTED__ = true

class AppErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, errorMessage: '' }
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || 'Unexpected rendering error.',
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          style={{
            fontFamily: 'Inter, system-ui, sans-serif',
            maxWidth: 520,
            margin: '80px auto',
            padding: 28,
            borderRadius: 16,
            border: '1px solid #e2e8f0',
            background: '#ffffff',
            color: '#0f172a',
          }}
        >
          <h2 style={{ margin: '0 0 10px' }}>Knowly AI encountered a display issue</h2>
          <p style={{ margin: '0 0 16px', color: '#475569' }}>
            {this.state.errorMessage}
          </p>
          <button
            type="button"
            onClick={() => {
              localStorage.removeItem('knowly_ai_access_token')
              sessionStorage.removeItem('knowly_ai_access_token')
              window.location.href = '/login'
            }}
            style={{
              padding: '10px 18px',
              borderRadius: 10,
              border: 'none',
              background: '#4f46e5',
              color: '#ffffff',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            Reset Session &amp; Reload
          </button>
        </div>
      )
    }
    return this.props.children
  }
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <AppErrorBoundary>
      <App />
    </AppErrorBoundary>
  </StrictMode>,
)
