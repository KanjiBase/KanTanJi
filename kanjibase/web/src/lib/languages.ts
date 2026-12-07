import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import type { Meta } from "../api/types";
import { useI18n } from "../i18n";

/** Content languages the server is configured with; empty until `/meta` has loaded. */
export function useContentLanguages(): { languages: string[]; primary: string | undefined } {
  const meta = useQuery({ queryKey: ["meta"], queryFn: () => get<Meta>("/meta"), staleTime: Infinity });
  return { languages: meta.data?.languages ?? [], primary: meta.data?.primary_language };
}

/** A language code's name in the UI language ("hr" -> "Croatian" / "chorvatština"). */
export function languageName(code: string, uiLanguage: string): string {
  return new Intl.DisplayNames([uiLanguage], { type: "language", fallback: "code" }).of(code) ?? code;
}

/** Label of the meaning input of one language. */
export function useMeaningLabel(): (lang: string) => string {
  const { lang: ui, t } = useI18n();
  const { primary } = useContentLanguages();
  return (lang) =>
    lang === primary
      ? t("Meaning ({language})", { language: languageName(lang, ui) })
      : t("Meaning ({language}, optional)", { language: languageName(lang, ui) });
}
