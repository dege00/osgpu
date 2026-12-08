import { createApp, watch } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import { atualizarUsuario, auth, pode } from './api'
import './tailwind.css'
import './style.css'
import { iniciarModoVisual } from './composables/useModoVisual'
import { definirIdentidadeLoja, iniciarTema } from './composables/useTema'

const routes = [
  { path: '/login', component: () => import('./views/Login.vue'), meta: { publico: true } },
  { path: '/r/:token', component: () => import('./views/Acompanhar.vue'), meta: { publico: true } },
  { path: '/', component: () => import('./views/Dashboard.vue') },
  { path: '/os', component: () => import('./views/OSList.vue') },
  { path: '/os/nova', component: () => import('./views/OSNova.vue'), meta: { funcao: 'os.criar' } },
  { path: '/os/:id', component: () => import('./views/OSDetalhe.vue') },
  { path: '/os/:id/imprimir', component: () => import('./views/OSImprimir.vue') },
  { path: '/clientes', component: () => import('./views/Clientes.vue') },
  { path: '/estoque', component: () => import('./views/Estoque.vue') },
  { path: '/servicos', component: () => import('./views/Servicos.vue') },
  { path: '/financeiro', component: () => import('./views/Financeiro.vue'), meta: { funcao: 'financeiro.ver' } },
  { path: '/usuarios', component: () => import('./views/Usuarios.vue'), meta: { admin: true } },
  { path: '/configuracoes', component: () => import('./views/Configuracoes.vue') },
  { path: '/:slug', component: () => import('./views/LoginLoja.vue'), meta: { publico: true } },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]
const router = createRouter({ history: createWebHistory(), routes })
router.beforeEach((to) => {
  if (to.meta.publico) return true
  if (!auth.access) return '/login'
  if (to.meta.admin && auth.user?.cargo !== 'admin') return '/'
  if (to.meta.funcao && !pode(to.meta.funcao)) return '/'
})
iniciarModoVisual()
iniciarTema()   // aplica o tema salvo (cache) já na primeira pintura e atualiza pelo servidor
// Identidade da loja do usuário logado (logo e cores): reaplica quando o usuário muda.
watch(() => auth.user, (u) => definirIdentidadeLoja(u?.loja), { immediate: true, deep: true })
// Busca as funções atuais antes de montar: as rotas protegidas dependem delas.
;(async () => {
  if (auth.access) await atualizarUsuario()
  createApp(App).use(router).mount('#app')
})()
