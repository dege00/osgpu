import { reactive } from 'vue'

export const auth = reactive({
  access: localStorage.getItem('access') || '',
  refresh: localStorage.getItem('refresh') || '',
  user: JSON.parse(localStorage.getItem('user') || 'null'),
})

export function setSession({ access, refresh, usuario }) {
  if (access) { auth.access = access; localStorage.setItem('access', access) }
  if (refresh) { auth.refresh = refresh; localStorage.setItem('refresh', refresh) }
  if (usuario) { auth.user = usuario; localStorage.setItem('user', JSON.stringify(usuario)) }
}
export function logout() {
  auth.access = auth.refresh = ''; auth.user = null
  localStorage.clear()
  location.href = '/login'
}

async function renovar() {
  if (!auth.refresh) return { ok: false, status: 401 }
  let r
  try {
    r = await fetch('/api/auth/refresh/', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh: auth.refresh }) })
  } catch (e) {
    return { ok: false, status: 0, erro: e }  // erro de rede: não é culpa da sessão
  }
  if (!r.ok) return { ok: false, status: r.status }
  setSession(await r.json())
  return { ok: true }
}

// Renovação única: chamadas simultâneas compartilham a mesma tentativa, e a
// variável é limpa quando ela termina (evita disparar vários refresh iguais).
let renovando = null
function renovarUnico() {
  if (!renovando) renovando = renovar().finally(() => { renovando = null })
  return renovando
}

// Igual ao fetch, mas avisa o andamento do envio (0 a 100), que o fetch não informa.
function enviarComProgresso(url, { method, headers, body }, aoProgredir) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest()
    x.open(method, url)
    Object.entries(headers).forEach(([k, v]) => x.setRequestHeader(k, v))
    x.upload.onprogress = (e) => { if (e.lengthComputable) aoProgredir(Math.round((e.loaded / e.total) * 100)) }
    x.onload = () => resolve(new Response(x.status === 204 ? null : x.responseText, { status: x.status }))
    x.onerror = () => reject(new Error('Sem conexão. Tente de novo.'))
    x.send(body)
  })
}

export async function api(path, { method = 'GET', body, form, blob, aoProgredir } = {}, retry = true) {
  const headers = {}
  if (auth.access) headers.Authorization = `Bearer ${auth.access}`
  if (body) headers['Content-Type'] = 'application/json'
  const pedido = { method, headers, body: form || (body ? JSON.stringify(body) : undefined) }
  const r = await (aoProgredir ? enviarComProgresso('/api' + path, pedido, aoProgredir) : fetch('/api' + path, pedido))
  // Não tenta renovar nas próprias rotas de autenticação (evita laço).
  const rotaAuth = path === '/auth/login/' || path === '/auth/refresh/'
  if (r.status === 401 && retry && auth.refresh && !rotaAuth) {
    const res = await renovarUnico()
    if (res.ok) return api(path, { method, body, form, blob, aoProgredir }, false)
    if (res.status === 401 || res.status === 400) {
      logout()  // refresh inválido/expirado: a sessão acabou de verdade
    } else {
      // 429, 5xx ou erro de rede: não desloga; só avisa quem chamou.
      const erro = new Error('Não foi possível renovar a sessão. Tente novamente.')
      erro.status = res.status
      throw erro
    }
  }
  if (r.status === 204) return null
  if (!r.ok) {
    const data = await r.json().catch(() => null)
    const msg = mensagemDoPlano(r.status, data) || data?.detail || (data && Object.entries(data).map(([k, v]) => (k === 'non_field_errors' ? '' : k + ': ') + [].concat(v).join(' ')).filter(Boolean).join(' | ')) || 'Erro inesperado'
    const erro = new Error(msg)
    erro.status = r.status
    erro.code = data?.code
    throw erro
  }
  if (blob) return r.blob()
  return r.json().catch(() => null)
}

// Funções liberadas para o usuário (veja backend/core/funcoes.py). Só esconde menus e botões:
// quem garante a permissão de verdade é o backend, que confere cada requisição.
export const pode = (funcao) => !!auth.user?.permissoes?.includes(funcao)

// Plano da loja (backend/core/planos.py). Também só esconde: o servidor responde 403 de qualquer jeito.
// Sem a lista "recursos" (app em cache de uma versão antiga), não esconde nada: o servidor decide.
export const temRecurso = (recurso) => {
  const recursos = auth.user?.loja?.recursos
  return Array.isArray(recursos) ? recursos.includes(recurso) : true
}

// Tela "Minha Loja": quem edita a vitrine ou, num plano sem ela, o administrador (vê a propaganda).
export const podeAbrirVitrine = () =>
  temRecurso('vitrine') ? pode('vitrine.editar') : auth.user?.cargo === 'admin'

export const MSG_PLANO = 'Este recurso não está no seu plano.'

// 403 do plano: "plano" ganha um texto fixo; os limites trazem a explicação do próprio servidor.
function mensagemDoPlano(status, data) {
  if (status !== 403 || !data?.code) return ''
  if (data.code === 'plano') return MSG_PLANO
  if (data.code === 'limite_os' || data.code === 'limite_usuarios') return data.detail || MSG_PLANO
  return ''
}

// Limite de OS do mês (uso_os vem do /auth/eu/). Sem os dados, não bloqueia nada.
export const limiteOsAtingido = () => auth.user?.loja?.uso_os?.restantes === 0
export const mensagemLimiteOs = () =>
  `Limite de ${auth.user?.loja?.uso_os?.limite} OS do mês atingido. Para criar mais, mude para um plano superior.`

// Aviso curto no topo da tela (ex.: ao ser redirecionado de uma página fora do plano).
export const aviso = reactive({ texto: '' })

// Recarrega o usuário (e as funções dele) do servidor: mudanças feitas pelo administrador
// aparecem ao reabrir o sistema, sem precisar sair e entrar de novo.
export async function atualizarUsuario() {
  try { setSession({ usuario: await api('/auth/eu/') }) } catch { /* sem rede: segue com o que está salvo */ }
}

export const brl = (v) => Number(v || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
export const dataBR = (d) => d ? new Date(d).toLocaleDateString('pt-BR') : '—'
export const dataHoraBR = (d) => d ? new Date(d).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '—'
export const STATUS = {
  orcamento: 'Orçamento', em_analise: 'Em análise', aguardando_peca: 'Aguardando peça',
  em_servico: 'Em serviço', finalizado: 'Finalizado', pago: 'Pago', cancelado: 'Cancelado',
}
