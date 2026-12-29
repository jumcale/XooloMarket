import "@testing-library/jest-dom/vitest";

import { setAccessToken } from "@/api/client";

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
