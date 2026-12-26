import { createContext, useContext } from "react";

export type ToastTone = "info" | "ok" | "warn" | "danger";

export interface Toast {
  id: string;
  message: string;
  tone: ToastTone;
}

export interface NotifyOptions {
  tone?: ToastTone;
  duration?: number;
}

export interface ToastContextValue {
  toasts: Toast[];
  notify: (message: string, options?: NotifyOptions) => string;
  dismiss: (id: string) => void;
  clear: () => void;
}

export const ToastContext = createContext<ToastContextValue | null>(null);

export function useToast(): ToastContextValue {
  const value = useContext(ToastContext);
  if (!value) {
    throw new Error("useToast must be used inside ToastProvider");
  }
  return value;
}
