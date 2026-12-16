import { useState } from 'react';
import {
  BookOpen,
  Check,
  Code2,
  Copy,
  FileCheck2,
  Languages,
  Loader2,
  Mail,
  NotebookPen,
  PenTool,
  Presentation,
  Sparkles,
} from 'lucide-react';
import MarkdownRenderer from '../components/common/MarkdownRenderer';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';
import { runProductivityToolApi } from '../services/knowlyApi';

const TOOLS = [
  { id: 'coding', label: 'Coding', icon: Code2, placeholder: 'Describe the function, bug fix, or API to generate...' },
  { id: 'writing', label: 'Writing', icon: PenTool, placeholder: 'Describe the article, blog post, or report section to draft...' },
  { id: 'email', label: 'Email', icon: Mail, placeholder: 'Who is the recipient and what should this email communicate?' },
  { id: 'presentation', label: 'Presentation', icon: Presentation, placeholder: 'Enter your presentation topic and audience...' },
  { id: 'notes', label: 'Notes', icon: NotebookPen, placeholder: 'Paste raw text or specify a linked document to convert into notes...' },
  { id: 'translator', label: 'Translator', icon: Languages, placeholder: 'Paste text to translate cleanly...' },
  { id: 'grammar', label: 'Grammar', icon: FileCheck2, placeholder: 'Paste text to check grammar, clarity, and punctuation...' },
  { id: 'study', label: 'Study', icon: BookOpen, placeholder: 'Enter a topic or link a document to generate flashcards & quizzes...' },
];

export default function ProductivityTools() {
  const { token, isDemoMode, handleSessionExpired } = useAuth();
  const { documents, showToast } = useKnowly();

  const [tool, setTool] = useState('coding');
  const [prompt, setPrompt] = useState('');
  const [targetLanguage, setTargetLanguage] = useState('Spanish');
  const [tone, setTone] = useState('Professional');
  const [progLang, setProgLang] = useState('Python');
  const [docId, setDocId] = useState('all');
  const [output, setOutput] = useState('');
  const [isRunning, setIsRunning] = useState(false);
  const [copied, setCopied] = useState(false);

  const activeTool = TOOLS.find((t) => t.id === tool) || TOOLS[0];

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!prompt.trim() || isRunning) return;
    setIsRunning(true);
    try {
      if (isDemoMode) {
        const linked = documents.find((d) => d.id === docId);
        setOutput(
          `### ${activeTool.label} Assistant Output\n\nGenerated structured ${activeTool.label} response for: **${prompt.trim()}**` +
            (linked ? `\n\nGrounded with document **${linked.name}**: ${linked.excerpt}` : '')
        );
      } else {
        const res = await runProductivityToolApi(
          token,
          {
            tool,
            prompt,
            target_language: tool === 'translator' ? targetLanguage : undefined,
            tone: ['writing', 'email'].includes(tool) ? tone : undefined,
            programming_language: tool === 'coding' ? progLang : undefined,
            document_id: docId !== 'all' ? docId : undefined,
          },
          handleSessionExpired
        );
        setOutput(res.output);
      }
    } catch (err) {
      showToast(err?.message || 'Productivity tool failed.', 'error');
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="card">
        <div className="card-body" style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
          {TOOLS.map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                type="button"
                className={`filter-pill ${tool === t.id ? 'active' : ''}`}
                onClick={() => {
                  setTool(t.id);
                  setOutput('');
                }}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
              >
                <Icon size={14} />
                {t.label}
              </button>
            );
          })}
        </div>
      </section>

      <section className="card">
        <div className="card-header">
          <h3 className="card-title">AI {activeTool.label} Assistant</h3>
        </div>
        <form className="card-body" onSubmit={handleGenerate} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <select
              className="select"
              style={{ width: 'auto', minWidth: 210 }}
              value={docId}
              onChange={(e) => setDocId(e.target.value)}
            >
              <option value="all">Optional Document Context: None</option>
              {documents.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.type})
                </option>
              ))}
            </select>

            {tool === 'coding' && (
              <select className="select" style={{ width: 'auto' }} value={progLang} onChange={(e) => setProgLang(e.target.value)}>
                {['Python', 'JavaScript', 'TypeScript', 'SQL', 'Go', 'Java'].map((l) => (
                  <option key={l} value={l}>{l}</option>
                ))}
              </select>
            )}
            {tool === 'translator' && (
              <select className="select" style={{ width: 'auto' }} value={targetLanguage} onChange={(e) => setTargetLanguage(e.target.value)}>
                {['Spanish', 'French', 'German', 'Arabic', 'Hindi', 'Japanese', 'Chinese'].map((l) => (
                  <option key={l} value={l}>{l}</option>
                ))}
              </select>
            )}
            {['writing', 'email'].includes(tool) && (
              <select className="select" style={{ width: 'auto' }} value={tone} onChange={(e) => setTone(e.target.value)}>
                {['Professional', 'Executive', 'Friendly', 'Persuasive', 'Academic'].map((l) => (
                  <option key={l} value={l}>{l}</option>
                ))}
              </select>
            )}
          </div>

          <textarea
            className="textarea"
            rows={4}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder={activeTool.placeholder}
          />

          <div>
            <button type="submit" className="btn btn-primary btn-sm" disabled={!prompt.trim() || isRunning}>
              {isRunning ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
              {isRunning ? 'Generating...' : `Run ${activeTool.label} Assistant`}
            </button>
          </div>
        </form>
      </section>

      {output && (
        <section className="card">
          <div className="card-header">
            <h3 className="card-title">Generated Result</h3>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={async () => {
                await navigator.clipboard.writeText(output);
                setCopied(true);
                window.setTimeout(() => setCopied(false), 1500);
              }}
            >
              {copied ? <Check size={13} /> : <Copy size={13} />}
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
          <div className="card-body">
            <MarkdownRenderer content={output} />
          </div>
        </section>
      )}
    </div>
  );
}
