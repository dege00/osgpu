<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { auth } from './api'
import AppShell from './components/AppShell.vue'
import PainelTema from './components/PainelTema.vue'
const route = useRoute()
const logado = computed(() => auth.access && !route.meta.publico)
const abas = computed(() => [
  { to: '/', t: 'Início', icone: 'pi pi-home' },
  { to: '/os', t: 'Ordens', icone: 'pi pi-wrench' },
  { to: '/clientes', t: 'Clientes', icone: 'pi pi-users' },
  { to: '/estoque', t: 'Estoque', icone: 'pi pi-box' },
  ...(auth.user?.cargo === 'admin' ? [
    { to: '/financeiro', t: 'Financeiro', icone: 'pi pi-dollar' },
    { to: '/usuarios', t: 'Usuários', icone: 'pi pi-user' },
  ] : []),
  { to: '/configuracoes', t: 'Ajustes', icone: 'pi pi-cog' },
])
</script>
<template>
  <AppShell v-if="logado" :abas="abas"><RouterView /></AppShell>
  <RouterView v-else />
  <PainelTema />
</template>
