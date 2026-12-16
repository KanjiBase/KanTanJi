import { useState } from "react";
import { Navigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, patch, post } from "../api/client";
import type { Role, User } from "../api/types";
import { useI18n } from "../i18n";
import { useAuth } from "../lib/auth";
import { ErrorBox, Loading, useToast } from "../components/ui";
import { languageName, useContentLanguages } from "../lib/languages";

/** Languages a person reviews texts in, as toggles. */
function ReviewLanguages({ value, onChange, disabled }: { value: string[]; onChange: (v: string[]) => void; disabled?: boolean }) {
  const { lang } = useI18n();
  const { languages } = useContentLanguages();
  return (
    <span className="row" style={{ gap: 4 }}>
      {languages.map((code) => {
        const on = value.includes(code);
        return (
          <button
            key={code}
            type="button"
            className={`btn small ${on ? "primary" : "ghost"}`}
            aria-pressed={on}
            disabled={disabled}
            title={languageName(code, lang)}
            onClick={() => onChange(on ? value.filter((c) => c !== code) : [...value, code])}
          >
            {code}
          </button>
        );
      })}
    </span>
  );
}

const ROLES: Role[] = ["contributor", "reviewer", "admin"];

export function UsersPage() {
  const { t } = useI18n();
  const { isAdmin, ready, user: me } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ["users"], queryFn: () => get<User[]>("/users"), enabled: isAdmin });
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("reviewer");
  const [reviewLanguages, setReviewLanguages] = useState<string[]>([]);
  const [resetFor, setResetFor] = useState<string | null>(null);
  const [newPassword, setNewPassword] = useState("");

  const update = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Partial<User> }) => patch<User>(`/users/${id}`, body),
    onSuccess: (u, { body }) => {
      if (body.review_languages) toast(t("{name} reviews texts in: {languages}.", { name: u.username, languages: u.review_languages.join(", ") || "—" }));
      else toast(t("{name} is now {role}.", { name: u.username, role: t(u.role) }));
      qc.invalidateQueries({ queryKey: ["users"] });
    },
  });
  const reset = useMutation({
    mutationFn: ({ id, password }: { id: string; password: string }) => patch<User>(`/users/${id}`, { password }),
    onSuccess: (u) => {
      toast(t("Password of {name} changed.", { name: u.username }));
      setResetFor(null);
      setNewPassword("");
    },
  });
  const create = useMutation({
    mutationFn: () => post<User>("/users", { username, password, role, review_languages: reviewLanguages }),
    onSuccess: () => {
      setUsername("");
      setPassword("");
      setReviewLanguages([]);
      qc.invalidateQueries({ queryKey: ["users"] });
    },
  });

  if (ready && !isAdmin) return <Navigate to="/" replace />;
  if (users.isLoading) return <Loading />;
  return (
    <>
      <h1>{t("People")}</h1>
      <p className="lede">
        {t("Contributors propose, reviewers merge and reject, admins also manage people and releases.")}{" "}
        {t("A contributor with review languages may also merge proposals that change nothing but texts in those languages.")}
      </p>
      <ErrorBox error={users.error ?? update.error ?? reset.error} />
      <div className="panel flush scroll-x">
        <table className="table">
          <thead>
            <tr>
              <th>{t("Username")}</th>
              <th>{t("Role")}</th>
              <th>{t("Reviews texts in")}</th>
              <th>{t("Active")}</th>
              <th>{t("Password")}</th>
            </tr>
          </thead>
          <tbody>
            {users.data?.map((u) => (
              <tr key={u.id}>
                <td>
                  {u.display_name} <span className="faint">@{u.username}</span>
                </td>
                <td>
                  <select className="select" style={{ width: "auto" }} value={u.role} disabled={u.id === me?.id} onChange={(e) => update.mutate({ id: u.id, body: { role: e.target.value as Role } })}>
                    {ROLES.map((r) => (
                      <option key={r} value={r}>
                        {t(r)}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  {u.role === "contributor" ? (
                    <ReviewLanguages value={u.review_languages ?? []} onChange={(v) => update.mutate({ id: u.id, body: { review_languages: v } })} disabled={update.isPending} />
                  ) : (
                    <span className="faint">{t("all")}</span>
                  )}
                </td>
                <td>
                  <input type="checkbox" checked={u.active} disabled={u.id === me?.id} onChange={(e) => update.mutate({ id: u.id, body: { active: e.target.checked } })} aria-label={t("Active")} />
                </td>
                <td>
                  {resetFor === u.id ? (
                    <form
                      className="row"
                      style={{ gap: 6 }}
                      onSubmit={(e) => {
                        e.preventDefault();
                        reset.mutate({ id: u.id, password: newPassword });
                      }}
                    >
                      <input className="input" style={{ width: 160 }} type="password" autoComplete="new-password" minLength={8} required autoFocus value={newPassword} onChange={(e) => setNewPassword(e.target.value)} aria-label={t("New password")} />
                      <button className="btn small primary" disabled={reset.isPending}>
                        {t("Set password")}
                      </button>
                      <button type="button" className="btn small ghost" onClick={() => setResetFor(null)}>
                        {t("Cancel")}
                      </button>
                    </form>
                  ) : (
                    <button className="btn small ghost" onClick={() => (setResetFor(u.id), setNewPassword(""))}>
                      {t("Set password")}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2>{t("Add a person")}</h2>
      <form
        className="panel row"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <input className="input" style={{ width: 180 }} placeholder={t("Username")} value={username} onChange={(e) => setUsername(e.target.value)} required />
        <input className="input" style={{ width: 180 }} type="password" placeholder={t("Password")} value={password} onChange={(e) => setPassword(e.target.value)} minLength={8} required />
        <select className="select" style={{ width: "auto" }} value={role} onChange={(e) => setRole(e.target.value as Role)}>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {t(r)}
            </option>
          ))}
        </select>
        {role === "contributor" && <ReviewLanguages value={reviewLanguages} onChange={setReviewLanguages} />}
        <button className="btn primary" disabled={create.isPending}>
          {t("Add")}
        </button>
      </form>
      <ErrorBox error={create.error} />
    </>
  );
}
