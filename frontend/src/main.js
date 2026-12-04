import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import PrimeVue from 'primevue/config'
import Aura from '@primeuix/themes/aura'
import { definePreset } from '@primeuix/themes'
import 'primeicons/primeicons.css'
import App from './App.vue'
import { auth } from './api'
import './style.css'
import { paletaCor } from './utils/cores'
import { iniciarModoVisual } from './composables/useModoVisual'
import { iniciarTema } from './composables/useTema'

const preset = definePreset(Aura, {
  semantic: {
    primary: {
      ...paletaCor('#1F6F54'),
      color: 'light-dark(#1F6F54, #3DBE8F)',
      contrastColor: 'light-dark(#FFFFFF, #06150F)',
      hoverColor: 'light-dark(#1A5E47, #5BD3A8)',
      activeColor: 'light-dark(#154D3A, #7BDFBB)',
    },
    focusRing: { color: 'light-dark(#1F6F54, #3DBE8F)' },
    highlight: {
      background: 'light-dark(#E9F5F0, #1D3A30)',
      focusBackground: 'light-dark(#CDEADF, #244A3D)',
      color: 'light-dark(#154D3A, #E8EEEB)',
      focusColor: 'light-dark(#113D2E, #E8EEEB)',
    },
    text: {
      color: 'light-dark(#1B2430, #E8EEEB)',
      hoverColor: 'light-dark(#1B2430, #E8EEEB)',
      mutedColor: 'light-dark(#566170, #9FB0A8)',
      hoverMutedColor: 'light-dark(#3E4954, #C3D0CA)',
    },
    content: {
      background: 'light-dark(#FFFFFF, #161D1A)',
      hoverBackground: 'light-dark(#F4F5F7, #1D2723)',
      borderColor: 'light-dark(#E3E6EA, #26302C)',
      color: 'light-dark(#1B2430, #E8EEEB)',
      hoverColor: 'light-dark(#1B2430, #E8EEEB)',
      borderRadius: '14px',
    },
    formField: {
      background: 'light-dark(#FFFFFF, #111815)',
      borderColor: 'light-dark(#E3E6EA, #26302C)',
      hoverBorderColor: 'light-dark(#CFD5DB, #35423C)',
      focusBorderColor: 'light-dark(#1F6F54, #3DBE8F)',
      color: 'light-dark(#1B2430, #E8EEEB)',
      placeholderColor: 'light-dark(#566170, #9FB0A8)',
      disabledBackground: 'light-dark(#F4F5F7, #1D2723)',
      disabledColor: 'light-dark(#566170, #7E8D86)',
      borderRadius: '10px',
    },
    overlay: {
      modal: {
        background: 'light-dark(#FFFFFF, #161D1A)',
        borderColor: 'light-dark(#E3E6EA, #26302C)',
        color: 'light-dark(#1B2430, #E8EEEB)',
      },
      popover: {
        background: 'light-dark(#FFFFFF, #161D1A)',
        borderColor: 'light-dark(#E3E6EA, #26302C)',
        color: 'light-dark(#1B2430, #E8EEEB)',
      },
      select: {
        background: 'light-dark(#FFFFFF, #161D1A)',
        borderColor: 'light-dark(#E3E6EA, #26302C)',
        color: 'light-dark(#1B2430, #E8EEEB)',
      },
    },
  },
})

const routes = [
  { path: '/login', component: () => import('./views/Login.vue'), meta: { publico: true } },
  { path: '/r/:token', component: () => import('./views/Acompanhar.vue'), meta: { publico: true } },
  { path: '/', component: () => import('./views/Dashboard.vue') },
  { path: '/os', component: () => import('./views/OSList.vue') },
  { path: '/os/nova', component: () => import('./views/OSNova.vue') },
  { path: '/os/:id', component: () => import('./views/OSDetalhe.vue') },
  { path: '/os/:id/imprimir', component: () => import('./views/OSImprimir.vue'), meta: { claro: true } },
  { path: '/clientes', component: () => import('./views/Clientes.vue') },
  { path: '/estoque', component: () => import('./views/Estoque.vue') },
  { path: '/financeiro', component: () => import('./views/Financeiro.vue'), meta: { admin: true } },
  { path: '/usuarios', component: () => import('./views/Usuarios.vue'), meta: { admin: true } },
  { path: '/configuracoes', component: () => import('./views/Configuracoes.vue') },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]
const router = createRouter({ history: createWebHistory(), routes })
router.beforeEach((to) => {
  if (to.meta.publico) return true
  if (!auth.access) return '/login'
  if (to.meta.admin && auth.user?.cargo !== 'admin') return '/'
})
iniciarModoVisual()   // aplica claro/escuro/sistema antes da primeira pintura
iniciarTema()         // aplica o tema salvo (cache) já na primeira pintura e atualiza pelo servidor
createApp(App).use(router).use(PrimeVue, {
  theme: { preset, options: { darkModeSelector: '.app-dark', cssLayer: false } },
}).mount('#app')
