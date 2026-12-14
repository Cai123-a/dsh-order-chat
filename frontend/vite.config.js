import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

const rootEnv = fileURLToPath(new URL('../', import.meta.url));

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, rootEnv, ''), ...process.env };
  const proxy = {
    '/api': {
      target: 'http://127.0.0.1:' + (env.API_PORT || '3030'),
      changeOrigin: false,
    },
  };
  const server = { host: '127.0.0.1', port: Number(env.WEB_PORT || 5173), strictPort: true, proxy };
  return { plugins: [react()], server, preview: server };
});
