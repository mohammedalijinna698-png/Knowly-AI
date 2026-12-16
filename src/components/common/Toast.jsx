import { CheckCircle2, AlertCircle } from 'lucide-react';
import { useKnowly } from '../../context/useKnowly';

export default function ToastContainer() {
  const { toasts } = useKnowly();

  if (!toasts.length) return null;

  return (
    <div className="toast-container" aria-live="polite">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`toast ${toast.variant === 'error' ? 'error' : ''}`}
        >
          {toast.variant === 'error' ? (
            <AlertCircle size={17} color="#fca5a5" />
          ) : (
            <CheckCircle2 size={17} color="#38bdf8" />
          )}
          <span>{toast.message}</span>
        </div>
      ))}
    </div>
  );
}
