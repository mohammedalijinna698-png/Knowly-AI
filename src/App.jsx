import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { KnowlyProvider } from './context/KnowlyContext';
import ProtectedRoute from './components/auth/ProtectedRoute';
import GuestRoute from './components/auth/GuestRoute';
import AppLayout from './components/layout/AppLayout';
import ToastContainer from './components/common/Toast';
import Login from './pages/Login';
import SignUp from './pages/SignUp';
import Dashboard from './pages/Dashboard';
import AIChat from './pages/AIChat';
import MyDocuments from './pages/MyDocuments';
import AISummarizer from './pages/AISummarizer';
import ChatHistory from './pages/ChatHistory';
import Settings from './pages/Settings';
import MultimodalStudio from './pages/MultimodalStudio';
import AIResearch from './pages/AIResearch';
import ProductivityTools from './pages/ProductivityTools';
import MemorySettings from './pages/MemorySettings';
import AIAgents from './pages/AIAgents';
import AdminDashboard from './pages/AdminDashboard';

export default function App() {
  return (
    <AuthProvider>
      <KnowlyProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<GuestRoute />}>
              <Route path="/login" element={<Login />} />
              <Route path="/signup" element={<SignUp />} />
            </Route>

            <Route element={<ProtectedRoute />}>
              <Route element={<AppLayout />}>
                <Route path="/" element={<Dashboard />} />
                <Route path="/chat" element={<AIChat />} />
                <Route path="/documents" element={<MyDocuments />} />
                <Route path="/summarizer" element={<AISummarizer />} />
                <Route path="/multimodal" element={<MultimodalStudio />} />
                <Route path="/research" element={<AIResearch />} />
                <Route path="/productivity" element={<ProductivityTools />} />
                <Route path="/agents" element={<AIAgents />} />
                <Route path="/memory" element={<MemorySettings />} />
                <Route path="/admin" element={<AdminDashboard />} />
                <Route path="/history" element={<ChatHistory />} />
                <Route path="/settings" element={<Settings />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Route>
          </Routes>
          <ToastContainer />
        </BrowserRouter>
      </KnowlyProvider>
    </AuthProvider>
  );
}
