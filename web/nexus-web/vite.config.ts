import { defineConfig } from 'vitest/config';
export default defineConfig({
  base: '/console/',
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
    target: 'es2020',
    rollupOptions: { output: { entryFileNames: 'assets/[name]-[hash].js',
      chunkFileNames: 'assets/[name]-[hash].js', assetFileNames: 'assets/[name]-[hash][extname]' } }
  },
  server: { host: '127.0.0.1', port: 5173, proxy: { '/api/v1': { target: 'https://127.0.0.1:8768', changeOrigin: true, secure: false } } },
  test: { environment: 'jsdom', globals: true }
});
