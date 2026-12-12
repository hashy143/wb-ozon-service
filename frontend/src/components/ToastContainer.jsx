import React from 'react';
import { CheckCircle2, Info, AlertTriangle } from 'lucide-react';

export default function ToastContainer({ toasts }) {
  if (!toasts.length) return null;

  return (
    <div className="toast-container">
      {toasts.map((t) => (
        <div key={t.id} className={`toast toast-${t.type || 'info'}`}>
          {t.type === 'success' && <CheckCircle2 size={16} />}
          {t.type === 'warning' && <AlertTriangle size={16} />}
          {(!t.type || t.type === 'info') && <Info size={16} />}
          <span>{t.message}</span>
        </div>
      ))}
    </div>
  );
}
