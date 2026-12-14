import '@testing-library/jest-dom';

// Node 25+ has its own localStorage global, empty without a file, which hides jsdom's
if (!globalThis.localStorage) {
  const { window } = (globalThis as unknown as { jsdom: { window: Window } }).jsdom;
  Object.defineProperty(globalThis, 'localStorage', { value: window.localStorage, configurable: true });
}
