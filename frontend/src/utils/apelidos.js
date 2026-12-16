// Apelidos (slug) reservados pelo sistema. Mesma lista do backend em `core/apelidos.py`.
// Mantenha as duas listas iguais: um apelido reservado nunca vira página de loja.
export const APELIDOS_RESERVADOS = [
  'login', 'os', 'clientes', 'estoque', 'servicos', 'financeiro', 'usuarios',
  'configuracoes', 'r', 'api', 'admin', 'media', 'static', 'assets', 'sw.js',
  'manifest.webmanifest', 'favicon.ico', 'robots.txt', 'senha', 'vitrine',
  'minha-loja',
]

const RESERVADOS = new Set(APELIDOS_RESERVADOS)

export const apelidoReservado = (slug) => RESERVADOS.has(String(slug || '').toLowerCase())
