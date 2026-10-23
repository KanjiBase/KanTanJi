import { useEffect, useRef, useState } from "react";
import { useI18n, type Language } from "../i18n";

// Flags are drawn, not emoji: Windows has no flag emoji and shows "CZ"/"GB" letters.
function Flag({ lang }: { lang: Language }) {
  return lang === "cs" ? (
    <svg className="flag" viewBox="0 0 6 4" aria-hidden="true">
      <rect width="6" height="2" fill="#fff" />
      <rect y="2" width="6" height="2" fill="#d7141a" />
      <path d="M0 0 3 2 0 4z" fill="#11457e" />
    </svg>
  ) : (
    <svg className="flag" viewBox="0 0 60 30" aria-hidden="true">
      <rect width="60" height="30" fill="#012169" />
      <path d="M0 0l60 30M60 0 0 30" stroke="#fff" strokeWidth="6" />
      <path d="M0 0l60 30M60 0 0 30" stroke="#c8102e" strokeWidth="2" />
      <path d="M30 0v30M0 15h60" stroke="#fff" strokeWidth="10" />
      <path d="M30 0v30M0 15h60" stroke="#c8102e" strokeWidth="6" />
    </svg>
  );
}

const LANGUAGES: [Language, string][] = [
  ["cs", "Čeština"],
  ["en", "English"],
];

/** One button with the current language's flag and name; opens the other choices. */
export function LanguageMenu() {
  const { lang, setLang, t } = useI18n();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  const current = LANGUAGES.find(([code]) => code === lang)!;
  return (
    <div className="lang-menu" ref={root}>
      <button className="btn small ghost" aria-haspopup="menu" aria-expanded={open} aria-label={t("Language")} onClick={() => setOpen(!open)}>
        <Flag lang={current[0]} /> {current[1]}
      </button>
      {open && (
        <div className="lang-options" role="menu">
          {LANGUAGES.map(([code, name]) => (
            <button
              key={code}
              role="menuitemradio"
              aria-checked={code === lang}
              className="btn small ghost"
              onClick={() => {
                setLang(code);
                setOpen(false);
              }}
            >
              <Flag lang={code} /> {name}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
