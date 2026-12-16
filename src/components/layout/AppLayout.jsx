import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';
import TopBar from './TopBar';
import { useKnowly } from '../../context/useKnowly';

export default function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { preferences } = useKnowly();

  return (
    <div className={`app-shell ${preferences.compactMode ? 'compact' : ''}`}>
      <Sidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="main-wrapper">
        <TopBar onOpenSidebar={() => setSidebarOpen(true)} />
        <main className="page-container">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
