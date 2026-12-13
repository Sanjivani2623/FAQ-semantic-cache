import { NavLink, Route, Routes } from "react-router-dom";
import { Analytics } from "./pages/Analytics";
import { CacheExplorer } from "./pages/CacheExplorer";
import { ChatPlayground } from "./pages/ChatPlayground";
import { EvaluationLab } from "./pages/EvaluationLab";
import { Home } from "./pages/Home";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `${isActive ? "font-medium text-ink" : "text-muted hover:text-ink"}`;

export default function App() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-rule">
        <div className="mx-auto flex max-w-[1100px] items-baseline justify-between px-6 py-4">
          <NavLink to="/" end className="font-display text-xl font-semibold text-ink">
            FAQ Semantic Cache
          </NavLink>
          <nav className="flex gap-6 text-sm">
            <NavLink to="/chat" className={navLinkClass}>
              Chat playground
            </NavLink>
            <NavLink to="/cache" className={navLinkClass}>
              Cache explorer
            </NavLink>
            <NavLink to="/analytics" className={navLinkClass}>
              Analytics
            </NavLink>
            <NavLink to="/evaluate" className={navLinkClass}>
              Evaluation lab
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-[1100px] px-6 py-10">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/evaluate" element={<EvaluationLab />} />
          <Route path="/chat" element={<ChatPlayground />} />
          <Route path="/cache" element={<CacheExplorer />} />
          <Route path="/analytics" element={<Analytics />} />
        </Routes>
      </main>
    </div>
  );
}
