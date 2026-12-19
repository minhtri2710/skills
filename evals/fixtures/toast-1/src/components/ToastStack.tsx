import { Toast, ToastProps } from "./Toast";

export function ToastStack({ toasts, onDismiss }: { toasts: Omit<ToastProps, "onDismiss">[]; onDismiss: (id: string) => void }) {
  return (
    <div className="toast-stack" aria-live="polite" style={{ position: "fixed", bottom: 24, right: 24, display: "grid", gap: 8 }}>
      {toasts.map((t) => (
        <Toast key={t.id} {...t} onDismiss={onDismiss} />
      ))}
    </div>
  );
}
