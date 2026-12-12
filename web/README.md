# Web

Vanilla TypeScript + Vite client. All synthesis happens here (Tone.js).

```
npm install
npm run dev      # http://localhost:5173, expects the API on http://localhost:5080
npm run build    # type-check + production build
```

The API base URL comes from `VITE_API_URL` (see `.env.example`).
The API contract is in [docs/note-format.md](../docs/note-format.md).
