import { useNavigate, useSearchParams } from "react-router-dom";
import { useI18n } from "../i18n";
import { KanjiEditor } from "../components/editor";

export function NewKanjiPage() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const char = params.get("char") ?? "";
  return (
    <>
      <h1>{t("Add a kanji")}</h1>
      <p className="lede">{t("Fill in what you know. Checks below point out anything that looks off before you send it for review.")}</p>
      <KanjiEditor
        key={char}
        original={null}
        initialChar={char}
        words={[]}
        onCancel={() => navigate(-1)}
      />
    </>
  );
}
