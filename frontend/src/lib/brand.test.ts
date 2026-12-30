import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import * as brand from "./brand";

// Read the shared test fixture only in Vitest, never in the browser bundle.
const expected = JSON.parse(
  readFileSync(new URL("../../../tests/brand.json", import.meta.url), "utf8"),
);

it("exports the public Studio identity and destinations", () => {
  expect(brand).toMatchObject({
    PRODUCT_NAME: expected.product,
    ORGANIZATION_NAME: expected.organization,
    ORGANIZATION_URL: expected.website,
    PRODUCT_URL: expected.product_url,
    GITHUB_REPO_SLUG: expected.repository,
    GITHUB_REPO_URL: `https://github.com/${expected.repository}`,
    STUDIO_CLOUD_URL: expected.cloud,
  });
});
