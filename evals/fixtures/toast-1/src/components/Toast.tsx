import { useEffect } from "react";
import "./Toast.css";

export type ToastProps = {
  id: string;
  message: string;
  tone?: "info" | "success" | "error";
  durationMs?: number;
  onDismiss: (id: string) => void;
};

export function Toast({ id, message, tone = "info", durationMs = 5000, onDismiss }: ToastProps) {
  useEffect(() => {
    const t = window.setTimeout(() => onDismiss(id), durationMs);
    return () => window.clearTimeout(t);
  }, [id, durationMs, onDismiss]);

  return (
    <div className={"toast toast--" + tone} role="status">
      <span className="toast__message">{message}</span>
      <button className="toast__close" aria-label="Dismiss" onClick={() => onDismiss(id)}>
        x
      </button>
    </div>
  );
}
