import { defineConfig } from "vite";

// Em desenvolvimento, o Vite repassa /api e /ws para o servidor do jogo (FastAPI).
// MAPAS_API_PORTA muda a porta do servidor (vários ambientes de desenvolvimento em paralelo).
// O build de produção leva só o index.html; comparacao.html (teste de arte) fica no modo dev.
const API = `127.0.0.1:${process.env.MAPAS_API_PORTA ?? "8001"}`;

export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      "/api": `http://${API}`,
      "/ws": { target: `ws://${API}`, ws: true },
    },
  },
});
