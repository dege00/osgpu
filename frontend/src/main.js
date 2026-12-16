import { createApp, watch } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import { atualizarUsuario, auth, aviso, MSG_PLANO, pode, podeAbrirVitrine, temRecurso } from './api'
import './tailwind.css'
import './style.css'
import { iniciarModoVisual } from './composables/useModoVisual'
import { definirIdentidadeLoja, iniciarTema } from './composables/useTema'
import { aplicarPwaLoja, iniciarPwaLoja, restaurarPwa } from './composables/usePwaLoja'

const routes = [
  { path: '/login', component: () => import('./views/Login.vue'), meta: { publico: true } },
  { path: '/r/:token', component: () => import('./views/Acompanhar.vue'), meta: { publico: true } },
  { path: '/', component: () => import('./views/Dashboard.vue') },
  { path: '/os', component: () => import('./views/OSList.vue') },
  { path: '/os/nova', component: () => import('./views/OSNova.vue'), meta: { funcao: 'os.criar' } },
  { path: '/os/:id', component: () => import('./views/OSDetalhe.vue') },
  { path: '/os/:id/imprimir', component: () => import('./views/OSImprimir.vue'), meta: { recurso: 'pdf' } },
  { path: '/clientes', component: () => import('./views/Clientes.vue') },
  { path: '/estoque', component: () => import('./views/Estoque.vue'), meta: { recurso: 'estoque' } },
  { path: '/servicos', component: () => import('./views/Servicos.vue') },
  { path: '/minha-loja', component: () => import('./views/MinhaLoja.vue'), meta: { acesso: podeAbrirVitrine } },
  { path: '/financeiro', component: () => import('./views/Financeiro.vue'), meta: { funcao: 'financeiro.ver', recurso: 'financeiro' } },
  { path: '/usuarios', component: () => import('./views/Usuarios.vue'), meta: { admin: true, recurso: 'administracao' } },
  { path: '/configuracoes', component: () => import('./views/Configuracoes.vue'), meta: { recurso: 'ajustes' } },
  { path: '/senha', component: () => import('./views/Senha.vue') },
  { path: '/:slug', component: () => import('./views/LoginLoja.vue'), meta: { publico: true } },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]
const router = createRouter({ history: createWebHistory(), routes })
router.beforeEach((to) => {
  if (to.meta.publico) return true
  if (!auth.access) return '/login'
  if (to.meta.admin && auth.user?.cargo !== 'admin') return '/'
  if (to.meta.recurso && !temRecurso(to.meta.recurso)) {
    Object.assign(aviso, { texto: MSG_PLANO, rota: '/' })
    return '/'
  }
  if (to.meta.acesso && !to.meta.acesso()) return '/'
  if (to.meta.funcao && !pode(to.meta.funcao)) return '/'
})
// O aviso de plano vale só para a tela para onde a pessoa foi mandada; some na navegação seguinte.
router.afterEach((to) => { if (aviso.texto && to.path !== aviso.rota) aviso.texto = '' })
iniciarModoVisual()
iniciarTema()   // aplica o tema salvo (cache) já na primeira pintura e atualiza pelo servidor
iniciarPwaLoja()   // guarda o manifest/título padrão antes de qualquer troca por loja
// Identidade da loja do usuário logado (logo, cores e app instalável): reaplica quando o usuário muda.
watch(() => auth.user, (u) => {
  definirIdentidadeLoja(u?.loja)
  if (u?.loja?.slug) aplicarPwaLoja(u.loja)   // loja com apelido tem manifest próprio
  else restaurarPwa()                          // sem loja (ou sem apelido): volta ao OSGPU
}, { immediate: true, deep: true })
// Busca as funções atuais antes de montar: as rotas protegidas dependem delas.
;(async () => {
  if (auth.access) await atualizarUsuario()
  createApp(App).use(router).mount('#app')
})()
