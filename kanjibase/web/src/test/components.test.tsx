import { fireEvent, render, screen } from "@testing-library/react";
import { I18nProvider } from "../i18n";
import { Ruby, SeverityPills, Who } from "../components/ui";
import { FieldValueDiff } from "../components/diff";
import { LanguageMenu } from "../components/language";

const wrap = (ui: React.ReactNode, language: "cs" | "en" = "en") => render(<I18nProvider language={language}>{ui}</I18nProvider>);

describe("components", () => {
  it("renders furigana as ruby", () => {
    const { container } = wrap(<Ruby text="一<いち>年<ねん>" />);
    expect(container.querySelectorAll("ruby")).toHaveLength(2);
    expect(container.querySelector("rt")?.textContent).toBe("いち");
  });

  it("shows broken markup as typed", () => {
    wrap(<Ruby text="一<いち" />);
    expect(screen.getByText("一<いち")).toBeInTheDocument();
  });

  it("marks added and removed list items", () => {
    const { container } = wrap(<FieldValueDiff change={{ field: "onyomi", before: ["イチ"], after: ["イツ"], added: ["イツ"], removed: ["イチ"] }} />);
    expect(container.querySelector("ins")?.textContent).toBe("イツ");
    expect(container.querySelector("del")?.textContent).toBe("イチ");
  });

  it("shows readings and notes readably, not as JSON", () => {
    const minor = { text: "ビャク", significance: 1 };
    const { container } = wrap(<FieldValueDiff change={{ field: "onyomi", before: [], after: [minor], added: [minor], removed: [] }} />);
    expect(container.querySelector("ins")?.textContent).toBe("ビャク (−)");
    wrap(<FieldValueDiff change={{ field: "notes", before: [], after: [{ label: "備考", text: "pozor", format: "plain", significance: 0 }] }} />);
    expect(screen.getByText("備考: pozor")).toBeInTheDocument();
  });

  it("inline-diffs edited text", () => {
    const { container } = wrap(<FieldValueDiff change={{ field: "meaning.cs", before: "Vlak", after: "vlak" }} />);
    expect(container.querySelector("ins")?.textContent).toBe("v");
    expect(container.querySelector("del")?.textContent).toBe("V");
  });

  it("tells guests apart and translates", () => {
    wrap(<Who author={{ name: "Jana", user_id: null, username: null, role: null, client: "abc", anonymous: true, email: null }} />, "cs");
    expect(screen.getByText(/host/)).toBeInTheDocument();
    wrap(<SeverityPills counts={{}} />, "cs");
    expect(screen.getByText("Bez problémů")).toBeInTheDocument();
  });

  it("switches language from one flag-and-name button", () => {
    wrap(
      <>
        <LanguageMenu />
        <SeverityPills counts={{}} />
      </>,
      "en",
    );
    const button = screen.getByRole("button", { name: "Language" });
    expect(button).toHaveTextContent("English");
    expect(button.querySelector("svg.flag")).not.toBeNull();
    fireEvent.click(button);
    fireEvent.click(screen.getByRole("menuitemradio", { name: /Čeština/ }));
    expect(screen.getByRole("button", { name: "Jazyk" })).toHaveTextContent("Čeština");
    expect(screen.getByText("Bez problémů")).toBeInTheDocument();
  });
});
