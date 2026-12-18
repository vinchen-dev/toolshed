import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router";
import { Layout } from "./Layout";
import "./app.css";
import "./embedded.css";

/** The old Setup address, kept for bookmarks: it opens the Settings tab that holds the same thing. */
function SetupMoved() {
  const { search } = useLocation();
  const uninstall = new URLSearchParams(search).get("uninstall");
  const to =
    uninstall === null
      ? `/settings/machine${search}`
      : `/settings/features?uninstall=${encodeURIComponent(uninstall)}`;
  return <Navigate to={to} replace />;
}

const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <BrowserRouter>
          <Routes>
            <Route path="/setup" element={<SetupMoved />} />
            <Route path="*" element={<Layout />} />
          </Routes>
        </BrowserRouter>
      </QueryClientProvider>
    </StrictMode>,
  );
}
