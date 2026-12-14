import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { I18nProvider } from "../i18n";
import { PublishingPanel, formatSize } from "../components/publishing";
import { CatalogPage } from "../pages/Catalog";
import type { Catalog, PublishingStatus } from "../api/types";

const auth = vi.hoisted(() => ({ isReviewer: false, isAdmin: false }));
vi.mock("../lib/auth", () => ({ useAuth: () => auth }));

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("../api/client", async (original) => ({ ...(await original<object>()), get: api.get, post: api.post }));

const progress = {
  total: 2,
  done: 1,
  reused: 0,
  failed: 0,
  current: "Kurz (pdf)",
  items: [
    { ordering: "Kurz", section: null, format: "anki", state: "built" as const, seconds: 3 },
    { ordering: "Kurz", section: "Lekce 1", format: "pdf", state: "building" as const, seconds: null },
  ],
};
const finished = { revision_id: 5, finished_at: "2026-11-02T10:00:00+00:00", size: 2_500_000, error_count: 0, progress };
const idle: PublishingStatus = { enabled: true, release: "1", revision_id: 5, current: finished, build: null, threshold: 80 };
const running: PublishingStatus = { ...idle, build: { status: "running", force: false, revision_id: 5, started_at: "2026-11-02T10:00:00+00:00", progress } };

const catalog: Catalog = {
  release: "1",
  revision_id: 5,
  language: "cs",
  languages: ["cs", "en", "hr"],
  threshold: 80,
  collections: [
    {
      id: "c",
      name: "Kurz",
      primary_name: "Kurz",
      description: "",
      kanji_count: 1,
      coverage: 100,
      published: true,
      languages: ["cs"],
      downloads: { anki: { url: "/db/data/cs/kurz/anki", size: 1_500_000 } },
      lessons: [{ key: "1", name: "Lekce 1", order: 1, kanji: ["一"], downloads: { pdf: { url: "/db/data/cs/kurz/lekce-1/pdf", size: 700_000 } } }],
    },
  ],
  formats: [],
  download_formats: [
    { key: "anki", title: "Anki", description: "Basic deck." },
    { key: "anki-advanced", title: "Anki advanced", description: "Deck with later words." },
    { key: "pdf", title: "PDF", description: "Printable sheet." },
  ],
  attribution: "",
  publishing: false,
};

function show(ui: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <I18nProvider language="en">{ui}</I18nProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const meta = { languages: ["cs", "en", "hr"], primary_language: "cs" };

function serve(status: PublishingStatus, shown: Catalog = catalog) {
  api.get.mockImplementation((path: string) =>
    Promise.resolve(path === "/publishing" ? status : path === "/meta" ? meta : shown),
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  auth.isReviewer = false;
  auth.isAdmin = false;
  api.post.mockResolvedValue({});
  vi.spyOn(window, "confirm").mockReturnValue(true);
});

describe("publishing panel", () => {
  it("tells visitors only how far the build is", async () => {
    serve(running);
    show(<PublishingPanel />);
    expect(await screen.findByText(/Preparing new files: 1 of 2/)).toBeInTheDocument();
    expect(screen.queryByText("Generate now")).not.toBeInTheDocument();
  });

  it("shows visitors nothing when all is ready", async () => {
    serve(idle);
    const { container } = show(<PublishingPanel />);
    await waitFor(() => expect(api.get).toHaveBeenCalled());
    expect(container.textContent).toBe("");
  });

  it("lets reviewers generate, but not release", async () => {
    auth.isReviewer = true;
    serve(idle);
    show(<PublishingPanel />);
    fireEvent.click(await screen.findByText("Generate now"));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/publishing/build", { force: false }));
    expect(screen.queryByText("Create release")).not.toBeInTheDocument();
  });

  it("asks before rebuilding everything", async () => {
    auth.isReviewer = true;
    serve(idle);
    show(<PublishingPanel />);
    fireEvent.click(await screen.findByText("Rebuild everything"));
    expect(window.confirm).toHaveBeenCalled();
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/publishing/build", { force: true }));
  });

  it("stops new builds while one runs and shows each file", async () => {
    auth.isReviewer = true;
    serve(running);
    show(<PublishingPanel />);
    expect(await screen.findByText("Generate now")).toBeDisabled();
    expect(screen.getByText(/Now: Kurz \(pdf\)/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Details"));
    expect(screen.getByText("Lekce 1")).toBeInTheDocument();
    expect(screen.getByText(/pdf: building/)).toBeInTheDocument();
    expect(screen.getByText(/anki: built · 3 s/)).toBeInTheDocument();
  });

  it("lets admins release, then starts the build", async () => {
    auth.isReviewer = true;
    auth.isAdmin = true;
    serve(idle);
    show(<PublishingPanel />);
    fireEvent.change(await screen.findByLabelText("Release tag"), { target: { value: "2026.12" } });
    fireEvent.click(screen.getByText("Create release"));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/releases", { tag: "2026.12" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/publishing/build", { force: false }));
  });
});

describe("languages", () => {
  it("tells reviewers which orderings a language still lacks, and why", async () => {
    auth.isReviewer = true;
    const coverage = [
      { id: "c", name: "Kurz", language: "cs", percent: 100, published: true, reason: null, unnamed_sections: [] },
      { id: "c", name: "Kurz", language: "hr", percent: 64, published: false, reason: "coverage" as const, unnamed_sections: [] },
      { id: "c", name: "Kurz", language: "en", percent: 0, published: false, reason: "name" as const, unnamed_sections: [] },
    ];
    serve({ ...idle, current: { ...finished, coverage } });
    show(<PublishingPanel />);
    expect(await screen.findByText(/Croatian: Kurz – 64 % translated, 80 % needed/)).toBeInTheDocument();
    expect(screen.getByText(/English: Kurz – the ordering has no name in this language/)).toBeInTheDocument();
    expect(screen.queryByText(/Czech: Kurz/)).not.toBeInTheDocument();
  });
});

describe("files that failed", () => {
  it("says when previous versions are still served", async () => {
    auth.isReviewer = true;
    const items = [{ ordering: "Kurz", section: null, format: "pdf", state: "kept" as const, seconds: 2 }];
    serve({ ...idle, current: { ...finished, error_count: 1, stale_count: 1, errors: ["pdf: boom"], progress: { ...progress, items } } });
    show(<PublishingPanel />);
    expect(await screen.findByText(/1 of them still serve their previous version/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Details"));
    expect(screen.getByText(/pdf: failed, previous version kept/)).toBeInTheDocument();
  });
});

describe("downloads page", () => {
  it("explains each format and shows sizes", async () => {
    serve(idle);
    show(<CatalogPage />);
    expect(await screen.findByText("What each download contains")).toBeInTheDocument();
    expect(screen.getByText("Deck with later words.")).toBeInTheDocument();
    expect(screen.getByText("1.5 MB")).toBeInTheDocument();
    expect(screen.getByText("700 kB")).toBeInTheDocument();
    expect(screen.getAllByText("Custom pack…")).toHaveLength(2);
  });

  it("asks for the catalogue in the chosen language", async () => {
    serve(idle);
    show(<CatalogPage />);
    expect(await screen.findByText("1.5 MB")).toBeInTheDocument();
    // The UI is in English, which the database has: that is the default.
    expect(api.get).toHaveBeenCalledWith("/catalog?language=en");
    fireEvent.change(screen.getByLabelText("Language of the downloads"), { target: { value: "hr" } });
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/catalog?language=hr"));
  });

  it("says how far an ordering is translated instead of offering nothing", async () => {
    const croatian: Catalog = {
      ...catalog,
      language: "hr",
      collections: [
        {
          ...catalog.collections[0],
          name: null,
          coverage: 64,
          published: false,
          downloads: {},
          lessons: [{ ...catalog.collections[0].lessons[0], name: null, downloads: {} }],
        },
      ],
    };
    serve(idle, croatian);
    const { unmount } = show(<CatalogPage />);
    expect(await screen.findByText(/Not available in Croatian yet: the ordering has no name in it/)).toBeInTheDocument();
    expect(screen.getByText("Help translate it").getAttribute("href")).toBe("/translations?lang=hr&collection=c");
    expect(screen.getByText("Kurz")).toBeInTheDocument();
    expect(screen.queryByText("Custom pack…")).not.toBeInTheDocument();
    unmount();

    serve(idle, { ...croatian, collections: [{ ...croatian.collections[0], name: "Tečaj" }] });
    show(<CatalogPage />);
    expect(await screen.findByText(/Not available in Croatian yet: 64 % of its kanji and words are translated, 80 % are needed/)).toBeInTheDocument();
  });

  it("does not blame translation for files still being built", async () => {
    const unbuilt = { ...catalog.collections[0], published: false, downloads: {}, lessons: [{ ...catalog.collections[0].lessons[0], downloads: {} }] };
    serve(idle, { ...catalog, collections: [unbuilt] });
    show(<CatalogPage />);
    expect(await screen.findByText("Kurz")).toBeInTheDocument();
    expect(screen.queryByText(/Not available/)).not.toBeInTheDocument();
  });

  it("formats sizes", () => {
    expect(formatSize(2_500_000)).toBe("2.5 MB");
    expect(formatSize(40_000)).toBe("40 kB");
  });
});
