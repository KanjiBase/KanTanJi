// UI strings are written in English in the code; `cs` maps them to Czech.
// Missing translations fall back to English, so a new string never breaks.
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { cs } from "./cs";
import { en } from "./en";

export type Language = "cs" | "en";
const KEY = "kb.lang";

function initial(): Language {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "cs" || saved === "en") return saved;
  } catch {
    /* storage unavailable */
  }
  return navigator.language?.startsWith("en") ? "en" : "cs";
}

type T = (text: string, vars?: Record<string, string | number>) => string;

const Ctx = createContext<{ lang: Language; setLang: (l: Language) => void; t: T }>({
  lang: "en",
  setLang: () => {},
  t: (s) => s,
});

export function I18nProvider({ children, language }: { children: ReactNode; language?: Language }) {
  const [lang, setLangState] = useState<Language>(language ?? initial);
  const setLang = useCallback((l: Language) => {
    setLangState(l);
    try {
      localStorage.setItem(KEY, l);
    } catch {
      /* ignore */
    }
    document.documentElement.lang = l;
  }, []);
  const t = useCallback<T>(
    (text, vars) => {
      let out = (lang === "cs" ? cs[text] : undefined) ?? en[text] ?? text;
      if (vars) for (const [k, v] of Object.entries(vars)) out = out.replaceAll(`{${k}}`, String(v));
      return out;
    },
    [lang],
  );
  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useI18n = () => useContext(Ctx);
export const useT = () => useContext(Ctx).t;
