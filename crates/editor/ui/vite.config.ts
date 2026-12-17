import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Tauri loads the dev server from `devUrl` in ../tauri.conf.json, so the port is fixed: with strictPort, Vite
// stops rather than move to another port the app would not find.
export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: { port: 5173, strictPort: true },
});
