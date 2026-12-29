import "@testing-library/jest-dom/vitest";

import { configure } from "@testing-library/react";

import { setAccessToken } from "@/api/client";

// Pages load lazily, and the first load compiles them.
configure({ asyncUtilTimeout: 8000 });

// jsdom has neither matchMedia nor scrollTo. next-themes still uses the old addListener names.
const noop = () => undefined;
const listeners = {
  addListener: noop,
  removeListener: noop,
  addEventListener: noop,
  removeEventListener: noop,
};
window.matchMedia = (media: string) =>
  ({ matches: false, media, onchange: null, dispatchEvent: () => false, ...listeners });
window.scrollTo = () => undefined;

afterEach(() => {
  localStorage.clear();
  setAccessToken(null);
  vi.unstubAllGlobals();
});
