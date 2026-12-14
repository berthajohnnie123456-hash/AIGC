import { defineConfig } from 'vite';

export default defineConfig({
  base: './',
  server: {
    host: '127.0.0.1',
    port: 5173,
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
  },
  build: {
    target: 'es2022',
    outDir: 'dist',
    assetsDir: 'assets',
    sourcemap: false,
    // Three.js alone is ~600 kB minified; keep the build log free of a
    // size warning that does not indicate a problem for this app.
    chunkSizeWarningLimit: 800,
  },
});
