import { useState, type ReactNode } from "react";
import { Navigate, NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get } from "./api/client";
import { useI18n } from "./i18n";
import { useAuth } from "./lib/auth";
import { Cell } from "./components/ui";
import { LanguageMenu } from "./components/language";
import { languageName } from "./lib/languages";
import { PasswordDialog } from "./components/password";
import { BrowsePage } from "./pages/Browse";
import { KanjiPage, EntityRedirect } from "./pages/Kanji";
import { KanaPage } from "./pages/Kana";
import { FixFindingsPage } from "./pages/FixFindings";
import { ProposalsPage } from "./pages/Proposals";
import { ProposalPage } from "./pages/Proposal";
import { MyProposalsPage } from "./pages/MyProposals";
import { HealthPage } from "./pages/Health";
import { ImportPage } from "./pages/Import";
import { BuildPage } from "./pages/Build";
import { CatalogPage } from "./pages/Catalog";
import { HistoryPage, RevisionPage } from "./pages/History";
import { LoginPage } from "./pages/Login";
import { UsersPage } from "./pages/Users";
import { OrderingsPage, OrderingPage } from "./pages/Orderings";
import { NewKanjiPage } from "./pages/NewKanji";
import { TranslationsPage } from "./pages/Translations";

interface Stats {
  counts: Record<string, number>;
  open_proposals: number;
  head_revision: number | null;
}

function Shell() {
  const { t, lang } = useI18n();
  const { user, isReviewer, isAdmin, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [changingPassword, setChangingPassword] = useState(false);
  const location = useLocation();
  const stats = useQuery({ queryKey: ["stats"], queryFn: () => get<Stats>("/stats"), refetchInterval: 60_000 });

  const item = (to: string, label: string, badge?: number) => (
    <NavLink to={to} className={({ isActive }) => `item ${isActive ? "active" : ""}`} onClick={() => setOpen(false)} end={to === "/" || to === "/proposals"}>
      <span>{label}</span>
      {!!badge && <span className="pill indigo">{badge}</span>}
    </NavLink>
  );

  return (
    <div className="shell">
      <header className="topbar">
        <button className="btn ghost" onClick={() => setOpen(!open)} aria-expanded={open} aria-label={t("Menu")}>
          ☰
        </button>
        <span className="row">
          <Cell char="漢" size="xs" /> <b>KanjiBase</b>
        </span>
        <span />
      </header>
      <nav className={`nav ${open ? "open" : ""}`} aria-label={t("Main")}>
        <NavLink to="/" className="brand" onClick={() => setOpen(false)}>
          <Cell char="漢" size="s" />
          <span>
            <b>KanjiBase</b>
            <div className="faint">KanTanJi</div>
          </span>
        </NavLink>
        {item("/", t("Kanji"))}
        {item("/kana", t("Kana words"))}
        {item("/orderings", t("Orderings"))}
        {item("/catalog", t("Downloads"))}
        {item("/build", t("Build a pack"))}
        {item("/translations", t("Translations"))}
        {item("/proposals/mine", t("My proposals"))}
        {user && (
          <>
            <div className="group">{t("Editing")}</div>
            {item("/proposals", t("Proposals"), stats.data?.open_proposals)}
            {item("/health", t("Data health"))}
            {item("/history", t("History"))}
            {item("/import", t("Import sheets"))}
            {isAdmin && item("/users", t("People"))}
          </>
        )}
        <div className="spacer" />
        <div className="me">
          {user ? (
            <div className="stack" style={{ gap: 6 }}>
              <span>
                {user.display_name} <span className="faint">· {t(user.role)}</span>
              </span>
              <div className="row" style={{ gap: 6 }}>
                <button className="btn small" onClick={logout}>
                  {t("Sign out")}
                </button>
                <button className="btn small ghost" onClick={() => setChangingPassword(true)}>
                  {t("Change password")}
                </button>
              </div>
            </div>
          ) : (
            <NavLink to={`/login?next=${encodeURIComponent(location.pathname)}`} className="btn small" onClick={() => setOpen(false)}>
              {t("Sign in")}
            </NavLink>
          )}
          <div style={{ marginTop: 10 }}>
            <LanguageMenu />
          </div>
          {isReviewer && <div className="faint" style={{ marginTop: 6 }}>{t("You can merge proposals.")}</div>}
          {!isReviewer && !!user?.review_languages?.length && (
            <div className="faint" style={{ marginTop: 6 }}>
              {t("You can merge texts in {languages}.", { languages: user.review_languages.map((l) => languageName(l, lang)).join(", ") })}
            </div>
          )}
        </div>
      </nav>
      <main className="main">
        <Outlet />
      </main>
      {changingPassword && <PasswordDialog onClose={() => setChangingPassword(false)} />}
    </div>
  );
}

/** The editing section (proposal queue, data health, history, import) needs an account. */
function SignedIn({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) return null;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<BrowsePage />} />
        <Route path="kanji/new" element={<NewKanjiPage />} />
        <Route path="kanji/:char" element={<KanjiPage />} />
        <Route path="kana" element={<KanaPage />} />
        <Route path="entity/:id" element={<EntityRedirect />} />
        <Route path="orderings" element={<OrderingsPage />} />
        <Route path="orderings/:id" element={<OrderingPage />} />
        <Route path="collections/*" element={<Navigate to="/orderings" replace />} />
        <Route path="proposals" element={<SignedIn><ProposalsPage /></SignedIn>} />
        <Route path="proposals/mine" element={<MyProposalsPage />} />
        <Route path="proposals/:id" element={<ProposalPage />} />
        <Route path="health" element={<SignedIn><HealthPage /></SignedIn>} />
        <Route path="health/edit" element={<SignedIn><FixFindingsPage /></SignedIn>} />
        <Route path="import" element={<SignedIn><ImportPage /></SignedIn>} />
        <Route path="build" element={<BuildPage />} />
        <Route path="translations" element={<TranslationsPage />} />
        <Route path="catalog" element={<CatalogPage />} />
        <Route path="history" element={<SignedIn><HistoryPage /></SignedIn>} />
        <Route path="history/:id" element={<SignedIn><RevisionPage /></SignedIn>} />
        <Route path="login" element={<LoginPage />} />
        <Route path="users" element={<UsersPage />} />
        <Route path="*" element={<div className="empty">Not found.</div>} />
      </Route>
    </Routes>
  );
}
