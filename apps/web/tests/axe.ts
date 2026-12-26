import axe from "axe-core";
import { expect } from "vitest";

/**
 * jsdom has no layout engine, so axe's color-contrast rule cannot evaluate.
 * Token contrast pairs are covered by the documented palette checks instead.
 */
export async function expectNoAxeViolations(container: HTMLElement): Promise<void> {
  const results = await axe.run(container, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(results.violations).toEqual([]);
}
