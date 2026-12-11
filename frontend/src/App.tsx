import { NavLink, Route, Routes } from "react-router-dom";
import { ChatPlayground } from "./pages/ChatPlayground";
import { EvaluationLab } from "./pages/EvaluationLab";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `${isActive ? "font-medium text-ink" : "text-muted hover:text-ink"}`;

export default function App() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-rule">
        <div className="mx-auto flex max-w-[1100px] items-baseline justify-between px-6 py-4">
          <span className="font-display text-xl font-semibold">FAQ Semantic Cache</span>
          <nav className="flex gap-6 text-sm">
            <NavLink to="/" end className={navLinkClass}>
              Evaluation lab
            </NavLink>
            <NavLink to="/chat" className={navLinkClass}>
              Chat playground
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-[1100px] px-6 py-10">
        <Routes>
          <Route path="/" element={<EvaluationLab />} />
          <Route path="/chat" element={<ChatPlayground />} />
        </Routes>
      </main>
    </div>
  );
}
