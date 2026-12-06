import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { Cell, ErrorBox, Segmented } from "../components/ui";

export function LoginPage() {
  const { t } = useI18n();
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(username, password);
      else await register(username, password, name);
      navigate(params.get("next") || "/", { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 420, margin: "40px auto" }}>
      <div className="row" style={{ marginBottom: 16 }}>
        <Cell char="入" size="l" />
        <div>
          <h1>{mode === "login" ? t("Sign in") : t("Create an account")}</h1>
          <span className="muted">{t("You can propose changes without an account. Signing in puts your name on them and opens the editing section: proposals, data health, history and import.")}</span>
        </div>
      </div>
      <form className="panel stack" onSubmit={submit}>
        <Segmented
          label={t("Account")}
          value={mode}
          onChange={setMode}
          options={[
            ["login", t("Sign in")],
            ["register", t("New account")],
          ]}
        />
        <label className="field">
          <span>{t("Username")}</span>
          <input className="input" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
        </label>
        {mode === "register" && (
          <label className="field">
            <span>{t("Display name")}</span>
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
        )}
        <label className="field">
          <span>{t("Password")}</span>
          <input
            className="input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            minLength={mode === "register" ? 8 : undefined}
            required
          />
          {mode === "register" && <span className="hint">{t("At least 8 characters.")}</span>}
        </label>
        <ErrorBox error={error} />
        <button className="btn primary" disabled={busy}>
          {mode === "login" ? t("Sign in") : t("Create account")}
        </button>
      </form>
    </div>
  );
}
