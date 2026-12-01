const ESCAPES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

/** Escapa texto vindo do servidor (apelidos, nomes) antes de entrar num innerHTML. */
export const esc = (valor: unknown): string => String(valor).replace(/[&<>"']/g, (c) => ESCAPES[c]);
