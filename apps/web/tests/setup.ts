import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

document.documentElement.lang = "en";

afterEach(() => {
  cleanup();
});
