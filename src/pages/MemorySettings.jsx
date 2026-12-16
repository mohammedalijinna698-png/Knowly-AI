import { useCallback, useEffect, useState } from 'react';
import {
  Brain,
  Check,
  Loader2,
  Plus,
  Save,
  Shield,
  Sparkles,
  ToggleLeft,
  ToggleRight,
  Trash2,
} from 'lucide-react';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';
import { formatRelativeDate } from '../data/demoData';
import {
  clearAllMemoriesApi,
  createMemoryApi,
  deleteMemoryApi,
  getMemoryStateApi,
  updateMemoryApi,
  updateMemoryInstructionsApi,
} from '../services/knowlyApi';

const CATEGORIES = [
  { id: 'preference', label: 'Preference' },
  { id: 'knowledge', label: 'Personal Knowledge' },
  { id: 'instruction', label: 'Instruction' },
  { id: 'fact', label: 'Fact' },
];

export default function MemorySettings() {
  const { token, isDemoMode, handleSessionExpired } = useAuth();
  const { showToast } = useKnowly();

  const [loading, setLoading] = useState(false);
  const [savingInstructions, setSavingInstructions] = useState(false);
  const [creatingMemory, setCreatingMemory] = useState(false);

  const [customInstructions, setCustomInstructions] = useState('');
  const [responseTone, setResponseTone] = useState('balanced');
  const [responseDepth, setResponseDepth] = useState('structured');
  const [rememberContext, setRememberContext] = useState(true);

  const [memories, setMemories] = useState([]);
  const [newCategory, setNewCategory] = useState('knowledge');
  const [newKey, setNewKey] = useState('');
  const [newContent, setNewContent] = useState('');

  const loadMemoryState = useCallback(async () => {
    if (!token || isDemoMode) return;
    setLoading(true);
    try {
      const data = await getMemoryStateApi(token, handleSessionExpired);
      setCustomInstructions(data.custom_instructions || '');
      const prefs = data.preferences || {};
      setResponseTone(prefs.tone || 'balanced');
      setResponseDepth(prefs.depth || 'structured');
      setRememberContext(prefs.use_memory !== false);
      setMemories(data.memories || []);
    } catch (err) {
      showToast(err.message || 'Failed to load AI memory settings.', 'error');
    } finally {
      setLoading(false);
    }
  }, [token, isDemoMode, handleSessionExpired, showToast]);

  useEffect(() => {
    loadMemoryState();
  }, [loadMemoryState]);

  const handleSaveInstructions = async (e) => {
    e.preventDefault();
    const preferences = {
      tone: responseTone,
      depth: responseDepth,
      use_memory: rememberContext,
    };

    if (isDemoMode) {
      showToast('Custom instructions & preferences saved locally (demo mode).', 'success');
      return;
    }

    setSavingInstructions(true);
    try {
      await updateMemoryInstructionsApi(
        token,
        { customInstructions, preferences },
        handleSessionExpired
      );
      showToast('Personal AI instructions updated.', 'success');
    } catch (err) {
      showToast(err.message || 'Failed to save instructions.', 'error');
    } finally {
      setSavingInstructions(false);
    }
  };

  const handleCreateMemory = async (e) => {
    e.preventDefault();
    if (!newKey.trim() || !newContent.trim()) {
      showToast('Please enter both a memory label and content.', 'error');
      return;
    }

    if (isDemoMode) {
      const demoItem = {
        id: `demo-mem-${Date.now()}`,
        category: newCategory,
        key: newKey.trim(),
        content: newContent.trim(),
        enabled: true,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      setMemories((prev) => [demoItem, ...prev]);
      setNewKey('');
      setNewContent('');
      showToast('Memory added locally (demo mode).', 'success');
      return;
    }

    setCreatingMemory(true);
    try {
      const created = await createMemoryApi(
        token,
        {
          category: newCategory,
          key: newKey.trim(),
          content: newContent.trim(),
          enabled: true,
        },
        handleSessionExpired
      );
      setMemories((prev) => [created, ...prev]);
      setNewKey('');
      setNewContent('');
      showToast('Memory item saved to your personal knowledge base.', 'success');
    } catch (err) {
      showToast(err.message || 'Failed to add memory.', 'error');
    } finally {
      setCreatingMemory(false);
    }
  };

  const handleToggleMemory = async (item) => {
    const nextEnabled = !item.enabled;
    if (isDemoMode) {
      setMemories((prev) =>
        prev.map((m) => (m.id === item.id ? { ...m, enabled: nextEnabled } : m))
      );
      return;
    }

    try {
      const updated = await updateMemoryApi(
        token,
        item.id,
        { enabled: nextEnabled },
        handleSessionExpired
      );
      setMemories((prev) => prev.map((m) => (m.id === item.id ? updated : m)));
      showToast(nextEnabled ? 'Memory enabled.' : 'Memory paused.', 'info');
    } catch (err) {
      showToast(err.message || 'Failed to update memory.', 'error');
    }
  };

  const handleDeleteMemory = async (memoryId) => {
    if (isDemoMode) {
      setMemories((prev) => prev.filter((m) => m.id !== memoryId));
      return;
    }
    try {
      await deleteMemoryApi(token, memoryId, handleSessionExpired);
      setMemories((prev) => prev.filter((m) => m.id !== memoryId));
      showToast('Memory entry removed.', 'success');
    } catch (err) {
      showToast(err.message || 'Failed to delete memory.', 'error');
    }
  };

  const handleClearAll = async () => {
    if (memories.length === 0 && !customInstructions.trim()) return;
    if (isDemoMode) {
      setMemories([]);
      setCustomInstructions('');
      showToast('All local demo memories cleared.', 'success');
      return;
    }
    try {
      await clearAllMemoriesApi(token, handleSessionExpired);
      setMemories([]);
      setCustomInstructions('');
      showToast('All personal memories and custom instructions wiped.', 'success');
    } catch (err) {
      showToast(err.message || 'Failed to clear personal memory.', 'error');
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
            <Brain className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Personal AI Memory</h1>
            <p className="text-sm text-slate-500 mt-0.5">
              Customize how Knowly AI responds, store personal knowledge facts, and manage privacy controls.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={handleClearAll}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-rose-200 text-rose-600 hover:bg-rose-50 text-xs font-semibold transition-colors self-start sm:self-auto"
        >
          <Shield className="w-4 h-4" />
          Clear All Memory
        </button>
      </div>

      {loading ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-10 flex items-center justify-center gap-2 text-slate-500 text-sm">
          <Loader2 className="w-4 h-4 animate-spin" /> Loading personal memory...
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Custom Instructions & Preferences */}
          <form
            onSubmit={handleSaveInstructions}
            className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-5"
          >
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-indigo-600" />
              <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wider">
                Custom Instructions & Preferences
              </h2>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                What should Knowly AI know about you or always follow?
              </label>
              <textarea
                rows={5}
                value={customInstructions}
                onChange={(e) => setCustomInstructions(e.target.value)}
                placeholder="e.g., Always reply concisely with bullet points, prefer Python 3.11 examples, and cite page numbers when reading PDFs."
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Response Tone
                </label>
                <select
                  value={responseTone}
                  onChange={(e) => setResponseTone(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-800 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="balanced">Balanced</option>
                  <option value="professional">Executive / Formal</option>
                  <option value="concise">Direct & Concise</option>
                  <option value="teaching">Educational / Step-by-step</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Answer Structure
                </label>
                <select
                  value={responseDepth}
                  onChange={(e) => setResponseDepth(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-800 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="structured">Structured Headings</option>
                  <option value="brief">Quick Summary</option>
                  <option value="deep">Deep Technical</option>
                </select>
              </div>
            </div>

            <label className="flex items-center justify-between p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
              <div>
                <span className="text-xs font-semibold text-slate-800 block">
                  Apply Memory in RAG & AI Chat
                </span>
                <span className="text-[11px] text-slate-500">
                  Inject enabled memory items into AI prompts automatically
                </span>
              </div>
              <input
                type="checkbox"
                checked={rememberContext}
                onChange={(e) => setRememberContext(e.target.checked)}
                className="w-4 h-4 accent-indigo-600"
              />
            </label>

            <button
              type="submit"
              disabled={savingInstructions}
              className="w-full inline-flex items-center justify-center gap-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold py-2.5 px-4 rounded-xl transition-colors"
            >
              {savingInstructions ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Save className="w-4 h-4" />
              )}
              Save Instructions & Preferences
            </button>
          </form>

          {/* Personal Knowledge Base */}
          <div className="lg:col-span-7 space-y-6">
            <form
              onSubmit={handleCreateMemory}
              className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4"
            >
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wider">
                  Add Memory Entry
                </h2>
                <span className="text-xs text-slate-400">{memories.length} stored items</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <select
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                  className="rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-800 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  value={newKey}
                  onChange={(e) => setNewKey(e.target.value)}
                  placeholder="Label (e.g., Primary Role)"
                  className="sm:col-span-2 rounded-xl border border-slate-200 px-3.5 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={newContent}
                  onChange={(e) => setNewContent(e.target.value)}
                  placeholder="Memory detail (e.g., I am building a SaaS analytics platform in FastAPI)"
                  className="flex-1 rounded-xl border border-slate-200 px-3.5 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
                <button
                  type="submit"
                  disabled={creatingMemory}
                  className="inline-flex items-center gap-1.5 bg-slate-900 hover:bg-slate-800 disabled:opacity-60 text-white text-sm font-semibold px-4 py-2 rounded-xl transition-colors shrink-0"
                >
                  {creatingMemory ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Plus className="w-4 h-4" />
                  )}
                  Add
                </button>
              </div>
            </form>

            <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-3">
              <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wider">
                Saved Memories & Privacy Controls
              </h2>

              {memories.length === 0 ? (
                <div className="text-center py-8 text-sm text-slate-400">
                  No personal memories saved yet. Add preferences or facts above so Knowly AI remembers your context.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {memories.map((item) => (
                    <div
                      key={item.id}
                      className={`p-3.5 rounded-xl border transition-colors flex items-start justify-between gap-3 ${
                        item.enabled
                          ? 'border-slate-200 bg-slate-50/60'
                          : 'border-slate-100 bg-slate-50 opacity-60'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-700">
                            {item.category}
                          </span>
                          <span className="text-sm font-semibold text-slate-900">{item.key}</span>
                          {item.enabled && (
                            <span className="inline-flex items-center gap-1 text-[11px] text-emerald-600 font-medium">
                              <Check className="w-3 h-3" /> Active
                            </span>
                          )}
                        </div>
                        <p className="text-sm text-slate-600 mt-1">{item.content}</p>
                        {item.updated_at && (
                          <p className="text-[11px] text-slate-400 mt-1">
                            Updated {formatRelativeDate(item.updated_at)}
                          </p>
                        )}
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={() => handleToggleMemory(item)}
                          title={item.enabled ? 'Pause memory' : 'Enable memory'}
                          className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200/70 hover:text-indigo-600 transition-colors"
                        >
                          {item.enabled ? (
                            <ToggleRight className="w-5 h-5 text-indigo-600" />
                          ) : (
                            <ToggleLeft className="w-5 h-5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteMemory(item.id)}
                          title="Delete memory"
                          className="p-1.5 rounded-lg text-slate-400 hover:bg-rose-50 hover:text-rose-600 transition-colors"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
