<script setup>
// Convite para mudar de plano. O botão fica só aqui: trocar a forma de contratar não mexe nas telas.
import { computed } from 'vue'
import { Check } from 'lucide-vue-next'
import { auth } from '../api'
import { SITE_DUKON, WHATSAPP_UPGRADE } from '../config'

defineProps({
  titulo: { type: String, required: true },
  vantagens: { type: Array, required: true },
  disponivel: { type: String, required: true },
})

const destino = computed(() => {
  if (!WHATSAPP_UPGRADE) return SITE_DUKON
  const loja = auth.user?.loja
  const texto = `Olá! Quero fazer upgrade do plano da minha loja (${loja?.nome || ''}, plano ${loja?.plano_rotulo || loja?.plano || ''})`
  return `https://wa.me/${WHATSAPP_UPGRADE}?text=${encodeURIComponent(texto)}`
})
</script>

<template>
  <div>
    <h2>{{ titulo }}</h2>
    <ul v-if="vantagens.length">
      <li v-for="v in vantagens" :key="v"><Check :size="20" aria-hidden="true" />{{ v }}</li>
    </ul>
    <p class="mudo">{{ disponivel }}</p>
    <a class="btn" :href="destino" target="_blank" rel="noopener">Quero fazer upgrade</a>
  </div>
</template>

<style scoped>
ul { list-style: none; margin: 1rem 0; padding: 0 }
li { display: flex; gap: .6rem; padding: .35rem 0 }
li svg { flex: none; margin-top: .1rem; color: var(--acento-texto) }
p { margin: 0 0 1rem }
</style>
