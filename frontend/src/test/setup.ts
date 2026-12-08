import '@testing-library/jest-dom/vitest';
import React from 'react';
import { vi } from 'vitest';

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

globalThis.ResizeObserver = ResizeObserverMock;

// Ensure Recharts ResponsiveContainer renders children with non-zero dimensions in jsdom
vi.mock('recharts', async (importOriginal) => {
  const actual = await importOriginal<typeof import('recharts')>();
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        'div',
        { 'data-testid': 'recharts-container', style: { width: 800, height: 320 } },
        children,
      ),
  };
});

// Mock Plotly WebGL bundle in jsdom (no WebGL context in unit tests)
vi.mock('plotly.js-gl3d-dist-min', () => ({
  default: {
    react: vi.fn().mockResolvedValue(undefined),
    purge: vi.fn(),
  },
}));
