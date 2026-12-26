import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { applyAppearance } from "@ops/shared";
import { App } from "./App";
import { ToastProvider } from "./components/Toaster";
import { queryClient } from "./lib/api";
import { readInitialAppearance } from "./lib/appearance-storage";
import { ThemeProvider } from "./lib/theme";
import "./styles.css";

applyAppearance(readInitialAppearance());

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter basename="/next">
        <ThemeProvider>
          <ToastProvider>
            <App />
          </ToastProvider>
        </ThemeProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
