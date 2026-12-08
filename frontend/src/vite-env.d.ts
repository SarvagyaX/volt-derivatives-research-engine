/// <reference types="vite/client" />

declare module 'plotly.js-gl3d-dist-min' {
  const Plotly: {
    react: (
      root: HTMLElement,
      data: Record<string, unknown>[],
      layout?: Record<string, unknown>,
      config?: Record<string, unknown>,
    ) => Promise<void>;
    purge: (root: HTMLElement) => void;
  };
  export default Plotly;
}
