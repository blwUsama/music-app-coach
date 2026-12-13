import basicSsl from '@vitejs/plugin-basic-ssl'
import { defineConfig } from 'vite'

/** Where the API runs on this machine; LAN mode forwards /api here. */
const API_TARGET = 'http://localhost:5080'

// `npm run dev` serves localhost only; the API's CORS policy allows that exact origin
// (api/Hackstage.Api/appsettings.json).
// `npm run dev:lan` is for phones on the same Wi-Fi: browsers only open the microphone on
// HTTPS pages, so it serves HTTPS (self-signed) and proxies /api to the API, which keeps
// every request same-origin (no mixed content, no CORS).
export default defineConfig(({ mode }) => {
  const lan = mode === 'lan'
  return {
    plugins: lan ? [basicSsl()] : [],
    server: {
      port: 5173,
      strictPort: true,
      host: lan,
      proxy: lan ? { '/api': { target: API_TARGET, changeOrigin: true, rewrite: (path) => path.replace(/^\/api/, '') } } : undefined,
    },
  }
})
