<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import {
  ClipboardList, LayoutDashboard, LogOut, Monitor, Moon, Package, PanelLeftClose, PanelLeftOpen,
  Settings, Store, Sun, UserCog, Users, Wallet, Wrench,
} from 'lucide-vue-next'
import { auth, aviso, logout, pode, podeAbrirVitrine, temRecurso } from './api'
import { alternarModo, modo } from './composables/useModoVisual'
import LogoSecreta from './components/LogoSecreta.vue'
import PainelTema from './components/PainelTema.vue'

const route = useRoute()
const logado = computed(() => auth.access && !route.meta.publico)
const abas = computed(() => [
  { to: '/', t: 'Início', i: LayoutDashboard }, { to: '/os', t: 'Ordens', i: ClipboardList },
  { to: '/clientes', t: 'Clientes', i: Users },
  // Estoque e Financeiro somem se o plano da loja não os inclui (menu lateral e barra do celular).
  ...(temRecurso('estoque') ? [{ to: '/estoque', t: 'Estoque', i: Package }] : []),
  { to: '/servicos', t: 'Serviços', i: Wrench },
  // Única exceção à regra do plano: no grátis, o administrador vê o item e a tela mostra como contratar.
  ...(podeAbrirVitrine() ? [{ to: '/minha-loja', t: 'Minha Loja', i: Store }] : []),
  ...(pode('financeiro.ver') && temRecurso('financeiro') ? [{ to: '/financeiro', t: 'Financeiro', i: Wallet }] : []),
  // Ajustes: recurso "ajustes" (o grátis troca a senha pelo link da tela Início).
  // Usuários: recurso "administracao" (só o completo).
  ...(temRecurso('ajustes') ? [{ to: '/configuracoes', t: 'Ajustes', i: Settings }] : []),
  ...(auth.user?.cargo === 'admin' && temRecurso('administracao') ? [{ to: '/usuarios', t: 'Usuários', i: UserCog }] : []),
])

// Menu lateral recolhível (só no computador); a escolha fica salva no navegador.
const recolhido = ref(false)
try { recolhido.value = localStorage.getItem('menu_recolhido') === '1' } catch { /* só conveniência */ }
function alternarMenu() {
  recolhido.value = !recolhido.value
  try { localStorage.setItem('menu_recolhido', recolhido.value ? '1' : '0') } catch { /* só conveniência */ }
}

const iconeModo = computed(() => ({ sistema: Monitor, claro: Sun, escuro: Moon })[modo.value])
const nomeModo = computed(() => ({ sistema: 'Automático', claro: 'Claro', escuro: 'Escuro' })[modo.value])
// Rodapé do menu: recolhido = só o ícone, centralizado e sem o padding lateral que estourava a coluna de 4.5rem.
const botaoRodape = computed(() => (recolhido.value ? 'md:justify-center' : 'md:justify-start md:px-3'))
const ativo = 'bg-menu-ativo text-menu-fg md:shadow-[inset_3px_0_0_var(--menu-barra)]'
</script>

<template>
  <div v-if="logado" class="min-h-dvh md:grid print:block" :class="recolhido ? 'md:grid-cols-[4.5rem_1fr]' : 'md:grid-cols-[15rem_1fr]'">
    <aside class="no-print fixed inset-x-0 bottom-0 z-20 flex items-stretch gap-1 border-t border-menu-linha bg-menu px-2 pt-1 pb-[calc(.25rem+env(safe-area-inset-bottom))] text-menu-fg md:sticky md:top-0 md:h-dvh md:flex-col md:gap-4 md:border-t-0 md:p-4">
      <div class="hidden items-center gap-3 font-bold md:flex" :class="recolhido ? 'justify-center' : ''">
        <LogoSecreta :tamanho="recolhido ? 36 : 60" />
        <span v-if="!recolhido" class="truncate">{{ auth.user?.loja?.nome || 'OSGPU' }}</span>
      </div>

      <nav class="flex flex-1 gap-0.5 overflow-x-auto md:flex-col md:overflow-visible" aria-label="Menu principal">
        <RouterLink v-for="a in abas" :key="a.to" :to="a.to" :title="a.t"
          :active-class="a.to === '/' ? '' : ativo" :exact-active-class="ativo"
          class="flex flex-none flex-col items-center gap-0.5 rounded-lg px-2.5 py-1.5 text-[11px] font-medium text-menu-mudo no-underline hover:text-menu-fg md:flex-row md:gap-3 md:px-3 md:py-2.5 md:text-sm"
          :class="recolhido ? 'md:justify-center' : ''">
          <component :is="a.i" :size="20" :stroke-width="1.75" aria-hidden="true" />
          <span :class="recolhido ? 'md:hidden' : ''">{{ a.t }}</span>
        </RouterLink>
      </nav>

      <div class="flex items-center gap-1 md:flex-col md:items-stretch" :class="recolhido ? '' : 'md:gap-1.5'">
        <button type="button" :aria-label="`Modo visual: ${nomeModo}. Toque para alternar`" :title="`Modo visual: ${nomeModo}`"
          class="flex cursor-pointer items-center justify-center gap-3 rounded-lg border border-menu-linha bg-transparent p-2 text-menu-mudo hover:text-menu-fg"
          :class="botaoRodape"
          @click="alternarModo">
          <component :is="iconeModo" :size="18" :stroke-width="1.75" aria-hidden="true" />
          <span class="text-sm" :class="recolhido ? 'hidden' : 'hidden md:inline'">{{ nomeModo }}</span>
        </button>
        <button type="button" aria-label="Sair" title="Sair"
          class="flex cursor-pointer items-center justify-center gap-3 rounded-lg border border-menu-linha bg-transparent p-2 text-menu-mudo hover:text-menu-fg"
          :class="botaoRodape"
          @click="logout">
          <LogOut :size="18" :stroke-width="1.75" aria-hidden="true" />
          <span class="text-sm" :class="recolhido ? 'hidden' : 'hidden md:inline'">Sair</span>
        </button>
        <button type="button" :aria-label="recolhido ? 'Expandir menu' : 'Recolher menu'" :title="recolhido ? 'Expandir menu' : 'Recolher menu'"
          class="hidden cursor-pointer items-center justify-center gap-3 rounded-lg border-0 bg-transparent p-2 text-menu-mudo hover:text-menu-fg md:flex"
          :class="botaoRodape"
          @click="alternarMenu">
          <component :is="recolhido ? PanelLeftOpen : PanelLeftClose" :size="18" :stroke-width="1.75" aria-hidden="true" />
          <span v-if="!recolhido" class="text-sm">Recolher</span>
        </button>
      </div>
    </aside>

    <!-- Barra do topo só no celular: logo da loja + nome; no computador some (md:hidden). -->
    <header
      class="no-print sticky top-0 z-10 flex items-center gap-3 border-b border-menu-linha bg-menu px-3 pb-2 pt-[calc(0.5rem+env(safe-area-inset-top))] text-menu-fg md:hidden">
      <LogoSecreta :tamanho="30" />
      <span class="min-w-0 truncate text-sm font-bold" :title="auth.user?.loja?.nome || 'OSGPU'">
        {{ auth.user?.loja?.nome || 'OSGPU' }}
      </span>
    </header>

    <main class="mx-auto w-full max-w-[1100px] p-4 pb-24 md:p-6 print:max-w-none print:p-0">
      <div v-if="aviso.texto" class="card no-print" role="status">
        {{ aviso.texto }} <button type="button" class="chip" @click="aviso.texto = ''">OK</button>
      </div>
      <RouterView />
    </main>
  </div>
  <RouterView v-else />
  <PainelTema />
</template>
