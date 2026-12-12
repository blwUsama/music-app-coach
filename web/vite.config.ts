import { defineConfig } from 'vite'

// The API's CORS policy allows this exact origin (api/Hackstage.Api/appsettings.json).
export default defineConfig({
  server: { port: 5174, strictPort: true, host: true },
})
