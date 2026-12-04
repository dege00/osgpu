<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import Avatar from 'primevue/avatar'
import Button from 'primevue/button'
import Menu from 'primevue/menu'
import LogoSecreta from './LogoSecreta.vue'
import { auth, logout } from '../api'
import { alternarModo, escuro } from '../composables/useModoVisual'

defineProps({ abas: { type: Array, default: () => [] } })

const route = useRoute()
const recolhido = ref(false)
const menu = ref()
const nomeLoja = computed(() => auth.user?.loja?.nome || 'Assistec')
const nomeUsuario = computed(() => auth.user?.first_name || auth.user?.username || 'Usuário')
const iniciais = computed(() => nomeUsuario.value.trim().charAt(0).toUpperCase() || 'U')
const tituloModo = computed(() => (escuro.value ? 'Usar tema claro' : 'Usar tema escuro'))
const itensUsuario = [{ label: 'Sair', icon: 'pi pi-sign-out', command: logout }]

function abrirMenu(evento) {
  menu.value?.toggle(evento)
}
</script>

<template>
  <div class="app-shell" :class="{ recolhido }">
    <aside class="app-side">
      <RouterLink to="/" class="app-marca" :aria-label="nomeLoja">
        <LogoSecreta :tamanho="30" />
        <span v-if="!recolhido">{{ nomeLoja }}</span>
      </RouterLink>

      <nav class="app-nav" aria-label="Menu principal">
        <RouterLink v-for="a in abas" :key="a.to" :to="a.to" class="app-aba"
          :title="recolhido ? a.t : undefined" :aria-label="recolhido ? a.t : undefined">
          <i :class="a.icone" aria-hidden="true"></i>
          <span v-if="!recolhido">{{ a.t }}</span>
        </RouterLink>
      </nav>

      <div class="app-side-pe">
        <button class="app-recolher" type="button"
          :aria-label="recolhido ? 'Expandir menu' : 'Recolher menu'" :title="recolhido ? 'Expandir menu' : 'Recolher menu'"
          @click="recolhido = !recolhido">
          <i :class="recolhido ? 'pi pi-angle-right' : 'pi pi-angle-left'" aria-hidden="true"></i>
        </button>
      </div>
    </aside>

    <div class="app-principal">
      <header class="app-topo">
        <div class="app-topo-marca">
          <LogoSecreta :tamanho="26" />
          <span>{{ nomeLoja }}</span>
        </div>

        <div class="app-topo-acoes">
          <Button :icon="escuro ? 'pi pi-sun' : 'pi pi-moon'" severity="secondary" text rounded
            :aria-label="tituloModo" :title="tituloModo" @click="alternarModo" />
          <button class="app-usuario" type="button" aria-haspopup="menu" @click="abrirMenu">
            <Avatar :label="iniciais" shape="circle" />
            <span class="app-usuario-nome">{{ nomeUsuario }}</span>
            <i class="pi pi-angle-down" aria-hidden="true"></i>
          </button>
          <Menu ref="menu" :model="itensUsuario" :popup="true" />
        </div>
      </header>

      <main class="app-conteudo" :class="{ 'tela-clara': route.meta.claro }"><slot /></main>
    </div>

    <nav class="app-mobile" aria-label="Menu principal">
      <RouterLink v-for="a in abas" :key="a.to" :to="a.to" class="app-mobile-aba">
        <i :class="a.icone" aria-hidden="true"></i>
        <span>{{ a.t }}</span>
      </RouterLink>
    </nav>
  </div>
</template>
