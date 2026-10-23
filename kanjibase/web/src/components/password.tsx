import { useEffect, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { post } from "../api/client";
import { useI18n } from "../i18n";
import { ErrorBox, useToast } from "./ui";

/** Change your own password (the admin's initial one comes from the environment). */
export function PasswordDialog({ onClose }: { onClose: () => void }) {
  const { t } = useI18n();
  const toast = useToast();
  const dialog = useRef<HTMLDialogElement>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");

  useEffect(() => {
    dialog.current?.showModal?.();
  }, []);

  const change = useMutation({
    mutationFn: () => post<void>("/auth/password", { current_password: current, new_password: next }),
    onSuccess: () => {
      toast(t("Password changed."));
      onClose();
    },
  });
  const mismatch = !!repeat && next !== repeat;

  return (
    <dialog ref={dialog} className="dialog" onClose={onClose} aria-labelledby="password-title">
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          if (!mismatch) change.mutate();
        }}
      >
        <h2 id="password-title">{t("Change password")}</h2>
        <label className="field">
          <span>{t("Current password")}</span>
          <input className="input" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
        </label>
        <label className="field">
          <span>{t("New password")}</span>
          <input className="input" type="password" autoComplete="new-password" minLength={8} value={next} onChange={(e) => setNext(e.target.value)} required />
          <span className="hint">{t("At least 8 characters.")}</span>
        </label>
        <label className="field">
          <span>{t("New password again")}</span>
          <input className="input" type="password" autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} required aria-invalid={mismatch} />
          {mismatch && <span className="hint" style={{ color: "var(--del)" }}>{t("The passwords differ.")}</span>}
        </label>
        <ErrorBox error={change.error} />
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn ghost" onClick={onClose}>
            {t("Cancel")}
          </button>
          <button className="btn primary" disabled={change.isPending || mismatch}>
            {t("Change password")}
          </button>
        </div>
      </form>
    </dialog>
  );
}
