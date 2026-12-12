/** Base URL of the Hackstage API, without a trailing slash. */
export const API_URL: string = (import.meta.env.VITE_API_URL ?? 'http://localhost:5080').replace(/\/$/, '')
