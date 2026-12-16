import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { I18nProvider } from "../i18n";
import { ToastProvider } from "../components/ui";
import { ProposalPage } from "../pages/Proposal";

const api = vi.hoisted(() => ({ get: vi.fn(), put: vi.fn() }));
vi.mock("../api/client", async (original) => ({ ...(await original<object>()), get: api.get, put: api.put }));

const doc = (meaning: string) => ({ char: "一", meaning: { cs: meaning } });

function change(meaning: string, state = "clean") {
  return {
    id: 7,
    op: "update",
    entity_type: "kanji",
    entity_id: "e",
    key: "一",
    status: "pending",
    state,
    conflicts: [],
    base: doc("jedna"),
    data: doc(meaning),
    head: doc("jedna"),
    result: doc(meaning),
    // No "before": a changed text renders split per character, an added one whole.
    diff: [{ field: "meaning.cs", before: null, after: meaning }],
    diff_from_head: [{ field: "meaning.cs", before: null, after: meaning }],
  };
}

function proposal(meaning: string, state?: string) {
  return {
    id: 1,
    title: "Oprava",
    description: "",
    status: "open",
    source: "web",
    author: { name: "Jana", anonymous: true },
    created_at: "2026-11-02T10:00:00+00:00",
    counts: { create: 0, update: 1, delete: 0 },
    change_status: { pending: 1, accepted: 0, rejected: 0 },
    states: { clean: 1 },
    changes: [change(meaning, state)],
    change_total: 1,
    checks: null,
    comments: [],
    overlapping_proposals: [],
    permissions: { edit: true, review: true, withdraw: false },
  };
}

const META = { labels: [], licenses: ["unknown"], languages: ["cs", "en"], primary_language: "cs", attribution: "", reference: { kanjidic: false, words: false } };

/** A server that answers with whatever was saved last. */
function serve(meaning: string, state?: string) {
  let current = meaning;
  api.get.mockImplementation((path: string) => Promise.resolve(path === "/meta" ? META : proposal(current, state)));
  api.put.mockImplementation((_path: string, body: { data: { meaning: { cs: string } } }) => {
    current = body.data.meaning.cs;
    return Promise.resolve(proposal(current, state));
  });
}

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <I18nProvider language="en">
          <ToastProvider>
            <ProposalPage />
          </ToastProvider>
        </I18nProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function edit(meaning: string) {
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  fireEvent.change(await screen.findByLabelText("Meaning (Czech)"), { target: { value: meaning } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
}

beforeEach(() => {
  vi.clearAllMocks();
});

test("a reviewer sees every edit, each one starting from the last", async () => {
  serve("první");
  show();
  expect(await screen.findByText("první")).toBeInTheDocument();

  await edit("jednička");
  expect(await screen.findByText("jednička")).toBeInTheDocument();
  expect(screen.queryByText("první")).not.toBeInTheDocument();

  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  expect(await screen.findByLabelText("Meaning (Czech)")).toHaveValue("jednička");
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

  await edit("jedinka");
  expect(await screen.findByText("jedinka")).toBeInTheDocument();
  expect(screen.queryByText("jednička")).not.toBeInTheDocument();
  expect(api.put).toHaveBeenCalledTimes(2);
});

test("a rejected edit stays in the editor with the reason", async () => {
  serve("první");
  api.put.mockRejectedValue(new Error("Invalid kanji."));
  show();

  await edit("jednička");
  expect(await screen.findAllByText("Invalid kanji.")).not.toHaveLength(0);
  expect(await screen.findByLabelText("Meaning (Czech)")).toHaveValue("jednička");
});

test("an edit of a deleted entry is held for the merge and still shown", async () => {
  serve("první", "gone");
  show();

  await edit("jednička");
  expect(await screen.findByText("jednička")).toBeInTheDocument();
  expect(api.put).not.toHaveBeenCalled();
});

test("a reading whose importance changed shows as one edited reading", async () => {
  const { FieldValueDiff } = await import("../components/diff");
  const reading = (significance: number) => ({ text: "きわ・める", significance });
  render(
    <I18nProvider language="en">
      <FieldValueDiff change={{ field: "kunyomi", before: [reading(0)], after: [reading(1)], added: [reading(1)], removed: [reading(0)] }} />
    </I18nProvider>,
  );
  expect(screen.getAllByText("きわ・める")).toHaveLength(1);
  expect(screen.getByText("(−)", { exact: false }).tagName).toBe("INS");
  expect(document.querySelector("del")).toBeNull();
});
