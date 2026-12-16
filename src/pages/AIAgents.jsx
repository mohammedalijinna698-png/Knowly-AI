import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  Clock,
  Code2,
  FileSearch,
  GitBranch,
  Globe,
  Loader2,
  Play,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';
import { formatRelativeDate } from '../data/demoData';
import MarkdownRenderer from '../components/common/MarkdownRenderer';
import {
  deleteAgentTaskApi,
  listAgentTasksApi,
  runAgentTaskApi,
  uploadDocumentApi,
} from '../services/knowlyApi';

const AGENT_TYPES = [
  {
    id: 'research',
    label: 'Research Agent',
    desc: 'Plans research sub-questions, retrieves sources, and synthesizes findings.',
    icon: Globe,
  },
  {
    id: 'coding',
    label: 'Coding Agent',
    desc: 'Breaks down architecture, implementation steps, tests, and code output.',
    icon: Code2,
  },
  {
    id: 'document',
    label: 'Document Analysis Agent',
    desc: 'Extracts insights, risks, and action items from an uploaded document.',
    icon: FileSearch,
  },
  {
    id: 'workflow',
    label: 'Workflow Automation Agent',
    desc: 'Creates multi-step execution checklists, triggers, and validation gates.',
    icon: GitBranch,
  },
];

export default function AIAgents() {
  const { token, isDemoMode, handleSessionExpired } = useAuth();
  const { documents, showToast } = useKnowly();

  const [agentType, setAgentType] = useState('research');
  const [goal, setGoal] = useState('');
  const [documentId, setDocumentId] = useState('all');
  const [selectedPdf, setSelectedPdf] = useState(null);
  const [uploadedPdf, setUploadedPdf] = useState(null);
  const [runInBackground, setRunInBackground] = useState(false);

  const [isRunning, setIsRunning] = useState(false);
  const [loadingTasks, setLoadingTasks] = useState(false);
  const [tasks, setTasks] = useState([]);
  const [selectedTask, setSelectedTask] = useState(null);
  const [errorMessage, setErrorMessage] = useState('');
  const pdfDocuments = documents.filter((doc) => doc.type?.toUpperCase() === 'PDF');
  const selectedExistingPdf = pdfDocuments.find((doc) => doc.id === documentId);
  const hasSelectedPdf = Boolean(selectedPdf || selectedExistingPdf);

  const loadTasks = useCallback(async () => {
    if (!token || isDemoMode) return;
    try {
      const res = await listAgentTasksApi(token, handleSessionExpired);
      const list = res.tasks || [];
      setTasks(list);
      setSelectedTask((prev) => {
        if (!prev && list.length > 0) return list[0];
        if (prev) return list.find((t) => t.id === prev.id) || list[0] || null;
        return null;
      });
    } catch (err) {
      setErrorMessage(err?.message || 'Unable to load agent task history.');
    }
  }, [token, isDemoMode, handleSessionExpired]);

  const refreshTasks = async () => {
    setLoadingTasks(true);
    try {
      await loadTasks();
    } finally {
      setLoadingTasks(false);
    }
  };

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  const handlePdfSelection = (event) => {
    const file = event.target.files?.[0] || null;
    event.target.value = '';
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setSelectedPdf(null);
      setUploadedPdf(null);
      setErrorMessage('Please select a PDF file.');
      return;
    }

    setErrorMessage('');
    setDocumentId('all');
    setSelectedPdf(file);
    setUploadedPdf(null);
  };

  const handleRunAgent = async (e) => {
    e.preventDefault();
    if (goal.trim().length < 3) {
      setErrorMessage('Enter a prompt with at least 3 characters.');
      return;
    }
    if (!hasSelectedPdf) {
      setErrorMessage('Select an existing PDF or choose a PDF file before launching.');
      return;
    }
    setErrorMessage('');
    if (isDemoMode) {
      setErrorMessage('PDF analysis requires a connected backend account. Demo mode cannot upload or analyze PDFs.');
      return;
    }

    setIsRunning(true);
    try {
      let selectedDocumentId = selectedExistingPdf?.id;
      if (selectedPdf) {
        const document = uploadedPdf?.file === selectedPdf
          ? uploadedPdf.document
          : await uploadDocumentApi(token, selectedPdf, 'Uploaded', handleSessionExpired);
        if (document.processing_status === 'failed') {
          throw new Error(document.processing_error || 'The PDF could not be processed.');
        }
        if (!document.id) {
          throw new Error('The PDF upload completed without returning a document ID.');
        }
        setUploadedPdf({ file: selectedPdf, document });
        selectedDocumentId = document.id;
      }

      const task = await runAgentTaskApi(
        token,
        {
          agentType,
          goal: goal.trim(),
          documentId: selectedDocumentId,
          runInBackground,
        },
        handleSessionExpired
      );
      setTasks((prev) => [task, ...prev.filter((t) => t.id !== task.id)]);
      setSelectedTask(task);
      setGoal('');
      if (task.status === 'failed') {
        setErrorMessage(task.result_text || 'Agent execution failed.');
      } else {
        showToast(
          runInBackground
            ? 'Background agent queued. Refresh task history shortly for final output.'
            : 'Agent task completed.',
          'success'
        );
      }
    } catch (err) {
      setErrorMessage(err?.message || 'Agent execution failed.');
    } finally {
      setIsRunning(false);
    }
  };

  const handleDeleteTask = async (taskId) => {
    if (isDemoMode) {
      const next = tasks.filter((t) => t.id !== taskId);
      setTasks(next);
      if (selectedTask?.id === taskId) setSelectedTask(next[0] || null);
      return;
    }
    try {
      await deleteAgentTaskApi(token, taskId, handleSessionExpired);
      const next = tasks.filter((t) => t.id !== taskId);
      setTasks(next);
      if (selectedTask?.id === taskId) setSelectedTask(next[0] || null);
      setErrorMessage('');
      showToast('Agent task deleted.', 'success');
    } catch (err) {
      setErrorMessage(err?.message || 'Failed to delete task.');
    }
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-11 h-11 rounded-xl bg-violet-50 text-violet-600 flex items-center justify-center shrink-0">
            <Bot className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Advanced AI Agents</h1>
            <p className="text-sm text-slate-500 mt-0.5">
              Execute multi-step autonomous workflows for research, coding, document analysis, and automation.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={refreshTasks}
          disabled={loadingTasks || isDemoMode}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-50 text-xs font-semibold transition-colors disabled:opacity-50"
        >
          <RefreshCw className={`w-4 h-4 ${loadingTasks ? 'animate-spin' : ''}`} />
          Refresh History
        </button>
      </div>

      {/* Agent Runner */}
      <form
        onSubmit={handleRunAgent}
        className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-5"
      >
        {errorMessage && (
          <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700" role="alert">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {AGENT_TYPES.map((type) => {
            const Icon = type.icon;
            const active = agentType === type.id;
            return (
              <button
                key={type.id}
                type="button"
                onClick={() => setAgentType(type.id)}
                className={`text-left p-4 rounded-xl border transition-all ${
                  active
                    ? 'border-violet-500 bg-violet-50/70 ring-2 ring-violet-500/20'
                    : 'border-slate-200 hover:border-slate-300 bg-white'
                }`}
              >
                <div className="flex items-center gap-2 mb-1.5">
                  <Icon className={`w-4 h-4 ${active ? 'text-violet-600' : 'text-slate-500'}`} />
                  <span className="text-sm font-semibold text-slate-900">{type.label}</span>
                </div>
                <p className="text-xs text-slate-500 leading-relaxed">{type.desc}</p>
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-end">
          <div className="lg:col-span-7">
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Prompt / Task Objective
            </label>
            <input
              type="text"
              value={goal}
              onChange={(e) => {
                setGoal(e.target.value);
                if (errorMessage) setErrorMessage('');
              }}
              placeholder="e.g., Audit uploaded Q4 report, extract key risks, and draft an executive action plan"
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-violet-500"
            />
          </div>

          <div className="lg:col-span-5">
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Choose an uploaded PDF
            </label>
            <select
              value={documentId}
              onChange={(e) => {
                setDocumentId(e.target.value);
                setSelectedPdf(null);
                setUploadedPdf(null);
                setErrorMessage('');
              }}
              className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm text-slate-800 bg-white focus:outline-none focus:ring-2 focus:ring-violet-500"
            >
              <option value="all">
                {pdfDocuments.length ? 'Select an existing PDF' : 'No uploaded PDFs yet'}
              </option>
              {pdfDocuments.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.name}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-10">
            <label className="block text-xs font-semibold text-slate-700 mb-1.5" htmlFor="agent-pdf">
              Or choose a PDF from your device
            </label>
            <input
              id="agent-pdf"
              type="file"
              accept=".pdf,application/pdf"
              onChange={handlePdfSelection}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-violet-50 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-violet-700"
            />
            {selectedPdf && (
              <p className="mt-1 text-xs text-slate-500">
                Selected: {selectedPdf.name}
                {uploadedPdf?.file === selectedPdf ? ' • Uploaded and ready' : ''}
              </p>
            )}
          </div>

          <div className="lg:col-span-2">
            <button
              type="submit"
              disabled={isRunning || goal.trim().length < 3 || !hasSelectedPdf}
              className="w-full inline-flex items-center justify-center gap-2 bg-violet-600 hover:bg-violet-700 disabled:opacity-60 text-white text-sm font-semibold py-2.5 px-4 rounded-xl transition-colors"
            >
              {isRunning ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Play className="w-4 h-4" />
              )}
              Launch Agent
            </button>
          </div>
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-slate-600 cursor-pointer">
          <input
            type="checkbox"
            checked={runInBackground}
            onChange={(e) => setRunInBackground(e.target.checked)}
            className="w-4 h-4 accent-violet-600"
          />
          Run asynchronously via FastAPI background worker
        </label>
      </form>

      {/* Task History & Execution Trace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h2 className="text-sm font-semibold text-slate-900 uppercase tracking-wider">
            Agent Task History ({tasks.length})
          </h2>

          {tasks.length === 0 ? (
            <p className="text-sm text-slate-400 py-8 text-center">
              No agent runs yet. Launch an agent above to inspect multi-step execution traces.
            </p>
          ) : (
            <div className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
              {tasks.map((task) => {
                const selected = selectedTask?.id === task.id;
                return (
                  <div
                    key={task.id}
                    onClick={() => setSelectedTask(task)}
                    className={`p-3.5 rounded-xl border cursor-pointer transition-all flex items-start justify-between gap-2 ${
                      selected
                        ? 'border-violet-500 bg-violet-50/50'
                        : 'border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-violet-100 text-violet-700">
                          {task.agent_type}
                        </span>
                        <span
                          className={`text-[11px] font-medium inline-flex items-center gap-1 ${
                            task.status === 'completed'
                              ? 'text-emerald-600'
                              : task.status === 'failed'
                              ? 'text-rose-600'
                              : 'text-amber-600'
                          }`}
                        >
                          {task.status === 'completed' ? (
                            <CheckCircle2 className="w-3 h-3" />
                          ) : (
                            <Clock className="w-3 h-3" />
                          )}
                          {task.status}
                        </span>
                      </div>
                      <p className="text-sm font-medium text-slate-900 mt-1 line-clamp-2">
                        {task.goal}
                      </p>
                      <p className="text-[11px] text-slate-400 mt-1">
                        {formatRelativeDate(task.created_at)}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteTask(task.id);
                      }}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                      title="Delete task"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
          {!selectedTask ? (
            <div className="h-full min-h-[280px] flex flex-col items-center justify-center text-slate-400 text-sm">
              <Bot className="w-10 h-10 mb-2 opacity-40" />
              Select an agent run to view its step-by-step execution plan and final deliverable.
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex items-start justify-between gap-4 border-b border-slate-100 pb-4">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-wider text-violet-600">
                    {selectedTask.agent_type} agent
                  </span>
                  <h3 className="text-lg font-bold text-slate-900 mt-0.5">
                    {selectedTask.goal}
                  </h3>
                </div>
                <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 capitalize">
                  {selectedTask.status}
                </span>
              </div>

              {Array.isArray(selectedTask.steps_json) && selectedTask.steps_json.length > 0 && (
                <div className="space-y-2">
                  <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Multi-Step Execution Pipeline
                  </h4>
                  <div className="space-y-2">
                    {selectedTask.steps_json.map((step, idx) => (
                      <div
                        key={idx}
                        className="flex items-start gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200/70"
                      >
                        <div className="w-6 h-6 rounded-full bg-violet-600 text-white text-xs font-bold flex items-center justify-center shrink-0">
                          {step.step_number || step.step || idx + 1}
                        </div>
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-semibold text-slate-900">
                              {step.name || step.title || `Step ${idx + 1}`}
                            </span>
                            {step.status && (
                              <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-700">
                                {step.status}
                              </span>
                            )}
                          </div>
                          {step.detail && (
                            <p className="text-xs text-slate-600 mt-0.5">{step.detail}</p>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">
                  Final Agent Output
                </h4>
                <div className="p-4 rounded-xl bg-slate-900 text-slate-100 text-sm leading-relaxed font-sans max-h-[340px] overflow-y-auto">
                  <MarkdownRenderer
                    content={selectedTask.result_text || 'Task is queued or running in the background...'}
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
