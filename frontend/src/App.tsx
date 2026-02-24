import { Navigate, Route, Routes } from "react-router-dom";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { Toaster } from "@/components/ui/sonner";
import { Analytics } from "@/pages/Analytics";
import { Approvals } from "@/pages/Approvals";
import { Dashboard } from "@/pages/Dashboard";
import { Ingest } from "@/pages/Ingest";
import { ML } from "@/pages/ML";
import { Quality } from "@/pages/Quality";
import { Setup } from "@/pages/Setup";
import { Sources } from "@/pages/Sources";
import { Transform } from "@/pages/Transform";

export default function App() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-background text-foreground">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_left,rgba(79,248,232,0.12),transparent_45%),radial-gradient(ellipse_at_bottom_right,rgba(255,122,26,0.1),transparent_45%)]" />
      <div className="relative flex min-h-screen">
        <Sidebar />
        <div className="flex min-h-screen min-w-0 flex-1 flex-col">
          <TopBar />
          <main className="min-h-0 flex-1 overflow-auto">
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/setup" element={<Setup />} />
              <Route path="/sources" element={<Sources />} />
              <Route path="/ingest" element={<Ingest />} />
              <Route path="/quality" element={<Quality />} />
              <Route path="/transform" element={<Transform />} />
              <Route path="/ml" element={<ML />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/approvals" element={<Approvals />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
        </div>
      </div>
      <Toaster />
    </div>
  );
}
