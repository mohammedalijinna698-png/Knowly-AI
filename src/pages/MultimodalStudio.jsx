import { useRef, useState } from 'react';
import {
  FileText,
  Image as ImageIcon,
  Loader2,
  Mic,
  MicOff,
  Send,
  Sparkles,
  Video,
  Volume2,
} from 'lucide-react';
import MarkdownRenderer from '../components/common/MarkdownRenderer';
import { useAuth } from '../context/useAuth';
import { useKnowly } from '../context/useKnowly';
import {
  analyzeImageApi,
  analyzeVideoApi,
  textToSpeechApi,
  transcribeAudioApi,
  voiceChatApi,
} from '../services/knowlyApi';

export default function MultimodalStudio() {
  const { token, isDemoMode, handleSessionExpired } = useAuth();
  const { documents, showToast } = useKnowly();

  const [activeTab, setActiveTab] = useState('image'); // 'image' | 'voice' | 'audio' | 'video'
  const [selectedDocId, setSelectedDocId] = useState('all');

  // Image + Doc state
  const [imageFile, setImageFile] = useState(null);
  const [imagePreviewUrl, setImagePreviewUrl] = useState('');
  const [imageQuestion, setImageQuestion] = useState('Analyze this image and summarize key details.');
  const [imageResult, setImageResult] = useState(null);
  const [isAnalyzingImage, setIsAnalyzingImage] = useState(false);

  // Voice conversation + TTS state
  const [voiceInput, setVoiceInput] = useState('');
  const [voiceTurns, setVoiceTurns] = useState([]);
  const [isListening, setIsListening] = useState(false);
  const [isVoiceBusy, setIsVoiceBusy] = useState(false);
  const recognitionRef = useRef(null);

  // Audio-to-text state
  const [audioFile, setAudioFile] = useState(null);
  const [audioResult, setAudioResult] = useState(null);
  const [isTranscribing, setIsTranscribing] = useState(false);

  // Video state
  const [videoFile, setVideoFile] = useState(null);
  const [videoQuestion, setVideoQuestion] = useState('Summarize the key scenes and topics.');
  const [videoTranscriptHint, setVideoTranscriptHint] = useState('');
  const [videoResult, setVideoResult] = useState(null);
  const [isAnalyzingVideo, setIsAnalyzingVideo] = useState(false);

  const handleSelectImage = (file) => {
    if (!file) return;
    setImageFile(file);
    setImagePreviewUrl(URL.createObjectURL(file));
    setImageResult(null);
  };

  const handleAnalyzeImage = async (e) => {
    e.preventDefault();
    if (!imageFile || isAnalyzingImage) return;
    setIsAnalyzingImage(true);
    try {
      if (isDemoMode) {
        const doc = documents.find((d) => d.id === selectedDocId);
        setImageResult({
          mode: doc ? 'image_document_combined' : 'image_analysis',
          answer: `Analyzed image **${imageFile.name}** (${Math.round(imageFile.size / 1024)} KB) for question: "${imageQuestion}".${doc ? `\n\nCombined with document **${doc.name}**: ${doc.excerpt}` : ''}`,
          media_info: { filename: imageFile.name, size_bytes: imageFile.size },
          model_used: 'demo-vision',
        });
      } else {
        const res = await analyzeImageApi(
          token,
          { file: imageFile, question: imageQuestion, documentId: selectedDocId },
          handleSessionExpired
        );
        setImageResult(res);
      }
      showToast('Image analysis complete');
    } catch (err) {
      showToast(err?.message || 'Unable to analyze image.', 'error');
    } finally {
      setIsAnalyzingImage(false);
    }
  };

  const toggleMic = () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      showToast('Live browser microphone dictation is unavailable here; type your prompt below.', 'info');
      return;
    }
    if (isListening && recognitionRef.current) {
      recognitionRef.current.stop();
      setIsListening(false);
      return;
    }
    const rec = new SpeechRec();
    rec.lang = 'en-US';
    rec.interimResults = false;
    rec.onresult = (event) => {
      const spoken = event.results?.[0]?.[0]?.transcript || '';
      if (spoken) setVoiceInput((prev) => (prev ? `${prev} ${spoken}` : spoken));
    };
    rec.onend = () => setIsListening(false);
    rec.onerror = () => setIsListening(false);
    recognitionRef.current = rec;
    setIsListening(true);
    rec.start();
  };

  const handleSpeak = async (text) => {
    if (!text) return;
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text.slice(0, 600));
      window.speechSynthesis.speak(utter);
      showToast('Playing speech output');
      return;
    }
    if (!isDemoMode && token) {
      try {
        const blob = await textToSpeechApi(token, { text }, handleSessionExpired);
        const audio = new Audio(URL.createObjectURL(blob));
        await audio.play();
      } catch (err) {
        showToast(err?.message || 'Unable to play TTS audio.', 'error');
      }
    }
  };

  const handleVoiceSend = async (e) => {
    e.preventDefault();
    const cleaned = voiceInput.trim();
    if (!cleaned || isVoiceBusy) return;
    setVoiceInput('');
    const userTurn = { role: 'user', content: cleaned };
    setVoiceTurns((prev) => [...prev, userTurn]);
    setIsVoiceBusy(true);
    try {
      let replyText = '';
      if (isDemoMode) {
        const doc = documents.find((d) => d.id === selectedDocId) || documents[0];
        replyText = doc
          ? `Voice response referencing ${doc.name}: ${doc.excerpt?.slice(0, 220)}`
          : `Voice Assistant received: "${cleaned}".`;
      } else {
        const res = await voiceChatApi(
          token,
          { message: cleaned, documentId: selectedDocId, history: voiceTurns },
          handleSessionExpired
        );
        replyText = res.answer;
      }
      setVoiceTurns((prev) => [...prev, { role: 'assistant', content: replyText }]);
    } catch (err) {
      showToast(err?.message || 'Voice chat failed.', 'error');
    } finally {
      setIsVoiceBusy(false);
    }
  };

  const handleTranscribe = async (e) => {
    e.preventDefault();
    if (!audioFile || isTranscribing) return;
    setIsTranscribing(true);
    try {
      if (isDemoMode) {
        setAudioResult({
          answer: `Audio **${audioFile.name}** (${Math.round(audioFile.size / 1024)} KB) validated in demo mode.`,
        });
      } else {
        const res = await transcribeAudioApi(token, { file: audioFile }, handleSessionExpired);
        setAudioResult(res);
      }
      showToast('Audio processed');
    } catch (err) {
      showToast(err?.message || 'Transcription failed.', 'error');
    } finally {
      setIsTranscribing(false);
    }
  };

  const handleAnalyzeVideo = async (e) => {
    e.preventDefault();
    if (!videoFile || isAnalyzingVideo) return;
    setIsAnalyzingVideo(true);
    try {
      if (isDemoMode) {
        setVideoResult({
          answer: `Video **${videoFile.name}** (${Math.round(videoFile.size / 1024)} KB) analyzed for "${videoQuestion}".${videoTranscriptHint ? `\n\nTranscript Hint: ${videoTranscriptHint}` : ''}`,
        });
      } else {
        const res = await analyzeVideoApi(
          token,
          {
            file: videoFile,
            question: videoQuestion,
            transcriptHint: videoTranscriptHint,
            documentId: selectedDocId,
          },
          handleSessionExpired
        );
        setVideoResult(res);
      }
      showToast('Video analysis complete');
    } catch (err) {
      showToast(err?.message || 'Video analysis failed.', 'error');
    } finally {
      setIsAnalyzingVideo(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <section className="card">
        <div className="card-body toolbar-row">
          <div className="filter-pills" role="tablist">
            {[
              { id: 'image', label: 'Image + Doc Q&A', icon: ImageIcon },
              { id: 'voice', label: 'Voice Chat & TTS', icon: Mic },
              { id: 'audio', label: 'Audio-to-Text', icon: Volume2 },
              { id: 'video', label: 'Video Understanding', icon: Video },
            ].map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === t.id}
                  className={`filter-pill ${activeTab === t.id ? 'active' : ''}`}
                  onClick={() => setActiveTab(t.id)}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
                >
                  <Icon size={14} />
                  {t.label}
                </button>
              );
            })}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <FileText size={15} color="var(--brand-indigo)" />
            <select
              className="select"
              style={{ width: 'auto', minWidth: 210, padding: '7px 10px', fontSize: '0.82rem' }}
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              aria-label="Combine with document"
            >
              <option value="all">No Linked Document</option>
              {documents.map((d) => (
                <option key={d.id} value={d.id}>
                  Link: {d.name} ({d.type})
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {activeTab === 'image' && (
        <section className="card">
          <div className="card-header">
            <h3 className="card-title">
              <ImageIcon size={18} color="var(--brand-indigo)" />
              Image Understanding &amp; Document Combined Analysis
            </h3>
          </div>
          <form className="card-body" onSubmit={handleAnalyzeImage} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <input
              type="file"
              accept=".png,.jpg,.jpeg,.webp,.gif"
              onChange={(e) => handleSelectImage(e.target.files?.[0])}
            />
            {imagePreviewUrl && (
              <img
                src={imagePreviewUrl}
                alt="Uploaded preview"
                style={{ maxHeight: 240, width: 'auto', alignSelf: 'flex-start', borderRadius: 12, border: '1px solid var(--border-color)' }}
              />
            )}
            <textarea
              className="textarea"
              rows={2}
              value={imageQuestion}
              onChange={(e) => setImageQuestion(e.target.value)}
              placeholder="Ask a question about this image (or compare it with your selected document)..."
            />
            <div>
              <button type="submit" className="btn btn-primary btn-sm" disabled={!imageFile || isAnalyzingImage}>
                {isAnalyzingImage ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
                {isAnalyzingImage ? 'Analyzing...' : 'Analyze Image'}
              </button>
            </div>
            {imageResult && (
              <div style={{ padding: 14, borderRadius: 12, background: 'var(--bg-surface-hover)', border: '1px solid var(--border-subtle)' }}>
                <MarkdownRenderer content={imageResult.answer} />
              </div>
            )}
          </form>
        </section>
      )}

      {activeTab === 'voice' && (
        <section className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Mic size={18} color="var(--brand-indigo)" />
              Voice-Based AI Conversation &amp; Text-to-Speech
            </h3>
          </div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxHeight: 340, overflowY: 'auto' }}>
              {voiceTurns.length === 0 ? (
                <p style={{ color: 'var(--text-muted)', fontSize: '0.88rem' }}>
                  Use the microphone or type below to start a voice conversation. Click Listen on any reply for text-to-speech playback.
                </p>
              ) : (
                voiceTurns.map((t, i) => (
                  <div
                    key={i}
                    style={{
                      padding: 12,
                      borderRadius: 12,
                      background: t.role === 'user' ? 'var(--brand-gradient-soft)' : 'var(--bg-surface-hover)',
                      border: '1px solid var(--border-subtle)',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4, fontSize: '0.76rem', fontWeight: 700 }}>
                      <span>{t.role === 'user' ? 'You' : 'Knowly AI Voice'}</span>
                      {t.role === 'assistant' && (
                        <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleSpeak(t.content)}>
                          <Volume2 size={12} />
                          Listen (TTS)
                        </button>
                      )}
                    </div>
                    <MarkdownRenderer content={t.content} />
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleVoiceSend} style={{ display: 'flex', gap: 8 }}>
              <button
                type="button"
                className={`btn btn-sm ${isListening ? 'btn-danger-soft' : 'btn-secondary'}`}
                onClick={toggleMic}
                title="Dictate via microphone"
              >
                {isListening ? <MicOff size={15} /> : <Mic size={15} />}
                {isListening ? 'Stop Mic' : 'Speak'}
              </button>
              <input
                type="text"
                className="input"
                value={voiceInput}
                onChange={(e) => setVoiceInput(e.target.value)}
                placeholder="Speak or type your message..."
              />
              <button type="submit" className="btn btn-primary btn-sm" disabled={!voiceInput.trim() || isVoiceBusy}>
                {isVoiceBusy ? <Loader2 size={14} className="spin" /> : <Send size={14} />}
                Send
              </button>
            </form>
          </div>
        </section>
      )}

      {activeTab === 'audio' && (
        <section className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Volume2 size={18} color="var(--brand-indigo)" />
              Audio-to-Text Transcription
            </h3>
          </div>
          <form className="card-body" onSubmit={handleTranscribe} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <input
              type="file"
              accept=".mp3,.wav,.m4a,.ogg,.webm"
              onChange={(e) => {
                setAudioFile(e.target.files?.[0] || null);
                setAudioResult(null);
              }}
            />
            <div>
              <button type="submit" className="btn btn-primary btn-sm" disabled={!audioFile || isTranscribing}>
                {isTranscribing ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
                Transcribe Audio
              </button>
            </div>
            {audioResult && (
              <div style={{ padding: 14, borderRadius: 12, background: 'var(--bg-surface-hover)', border: '1px solid var(--border-subtle)' }}>
                <MarkdownRenderer content={audioResult.answer} />
              </div>
            )}
          </form>
        </section>
      )}

      {activeTab === 'video' && (
        <section className="card">
          <div className="card-header">
            <h3 className="card-title">
              <Video size={18} color="var(--brand-indigo)" />
              Video Understanding
            </h3>
          </div>
          <form className="card-body" onSubmit={handleAnalyzeVideo} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <input
              type="file"
              accept=".mp4,.mov,.webm,.avi"
              onChange={(e) => {
                setVideoFile(e.target.files?.[0] || null);
                setVideoResult(null);
              }}
            />
            <input
              type="text"
              className="input"
              value={videoQuestion}
              onChange={(e) => setVideoQuestion(e.target.value)}
              placeholder="Question about this video..."
            />
            <textarea
              className="textarea"
              rows={2}
              value={videoTranscriptHint}
              onChange={(e) => setVideoTranscriptHint(e.target.value)}
              placeholder="Optional subtitle or transcript excerpt for deeper semantic understanding..."
            />
            <div>
              <button type="submit" className="btn btn-primary btn-sm" disabled={!videoFile || isAnalyzingVideo}>
                {isAnalyzingVideo ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
                Analyze Video
              </button>
            </div>
            {videoResult && (
              <div style={{ padding: 14, borderRadius: 12, background: 'var(--bg-surface-hover)', border: '1px solid var(--border-subtle)' }}>
                <MarkdownRenderer content={videoResult.answer} />
              </div>
            )}
          </form>
        </section>
      )}
    </div>
  );
}
