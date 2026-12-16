<script setup>
// Folha que sobe de baixo no celular e vira modal no computador. Use com v-if.
// (.self no cancel: desistir de escolher um arquivo também dispara "cancel", e não deve fechar a folha.)
// O <dialog> nativo já cuida do foco preso, do Esc e de devolver o foco ao fechar.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'

const props = defineProps({ titulo: { type: String, required: true }, travada: Boolean })
const emit = defineEmits(['fechar'])
const raiz = ref(null)

onMounted(() => raiz.value.showModal())
onBeforeUnmount(() => raiz.value?.close())
const fechar = () => { if (!props.travada) emit('fechar') }
</script>

<template>
  <dialog ref="raiz" class="folha" :aria-label="titulo" @cancel.self.prevent="fechar" @close="emit('fechar')">
    <header>
      <h2>{{ titulo }}</h2>
      <button type="button" class="fechar" aria-label="Fechar" :disabled="travada" @click="fechar"><X :size="22" aria-hidden="true" /></button>
    </header>
    <div class="conteudo"><slot /></div>
  </dialog>
</template>

<style scoped>
.folha { display: flex; flex-direction: column; width: 100%; max-width: 100%; max-height: 92dvh; margin: auto 0 0; padding: 0; border: 0; border-radius: 16px 16px 0 0; background: var(--card); color: var(--ink); overflow: hidden }
.folha::backdrop { background: rgb(0 0 0 / .55) }
header { display: flex; align-items: center; justify-content: space-between; gap: .75rem; padding: .75rem .5rem .75rem 1rem; border-bottom: 1px solid var(--linha) }
h2 { margin: 0; overflow-wrap: anywhere }
.fechar { display: grid; place-items: center; flex: none; width: 44px; height: 44px; border: 0; border-radius: 8px; background: none; color: var(--mudo); cursor: pointer }
.conteudo { overflow-y: auto; overscroll-behavior: contain; padding: 1rem 1rem calc(1rem + env(safe-area-inset-bottom)) }
@media (min-width: 768px) { .folha { width: min(520px, calc(100% - 2rem)); margin: auto; border-radius: 16px } }
</style>
