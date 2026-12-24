import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { AboutOverview } from "./AboutOverview";
import { APP_VERSION, releaseNotesFor } from "./aboutContent";

it("links once to the Deltropy homepage and the bound GitHub repo while showing the packaged release first", () => {
  const client = new QueryClient();
  const html = renderToStaticMarkup(
    <QueryClientProvider client={client}><AboutOverview /></QueryClientProvider>,
  );
  expect(html).toContain(">DeltaRAG Studio</h2>");
  expect(html).toContain(">Deltropy</span>");
  expect(html).toContain('src="/deltropy-logo.svg"');
  expect(html).toContain('src="/deltropy-logo-dark.svg"');
  expect(html).toContain('href="https://deltropy.com" target="_blank" rel="noopener noreferrer"');
  expect(html).toContain(">deltropy.com<");
  expect(html.match(/href="https:\/\/deltropy\.com"/g)).toHaveLength(1);
  expect(html).not.toContain("deltropy.com/product/deltarag");
  expect(html).toContain('href="https://github.com/Deltropy/DeltaRAG-Studio"');
  expect(html).not.toContain("deltarag.org");
  expect(html).not.toContain("Delta Studio");
  expect(html).not.toContain("DeltaRAG-Studio/DeltaRAG");
  for (const locale of ["en", "zh", "ja"] as const) {
    const notes = releaseNotesFor(locale);
    expect(new Set(notes.map((note) => note.version)).size).toBe(notes.length);
    expect(notes[0].version).toBe(`v${APP_VERSION}`);
    expect(notes.filter((note) => note.tag === "Current")).toHaveLength(1);
  }
  client.clear();
});
