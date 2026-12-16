<script setup>
// Chave liga/desliga. Não muda sozinha: quem usa grava no servidor e devolve o novo valor em "ligada".
defineProps({ ligada: Boolean, rotulo: { type: String, required: true }, nome: String, desabilitada: Boolean })
defineEmits(['alternar'])
</script>

<template>
  <button type="button" role="switch" class="chave" :aria-checked="ligada" :aria-label="nome" :disabled="desabilitada" @click="$emit('alternar')">
    <span class="trilho" aria-hidden="true"></span>{{ rotulo }}
  </button>
</template>

<style scoped>
.chave { display: inline-flex; align-items: center; gap: .35rem; min-height: 44px; padding: 0; border: 0; background: none; color: var(--ink); font: 500 .82rem var(--font); cursor: pointer }
.chave:disabled { opacity: .5; cursor: not-allowed }
.trilho { position: relative; flex: none; width: 34px; height: 20px; border-radius: 99px; background: var(--mudo); transition: background .15s }
.trilho::after { content: ''; position: absolute; top: 3px; left: 3px; width: 14px; height: 14px; border-radius: 50%; background: var(--card); transition: transform .15s }
[aria-checked=true] .trilho { background: var(--acento) }
[aria-checked=true] .trilho::after { transform: translateX(14px); background: var(--acento-fg) }
</style>
