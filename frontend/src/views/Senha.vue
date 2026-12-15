<script setup>
// Troca da própria senha para quem não tem a tela Ajustes (plano grátis). Link na tela Início.
import MinhaSenha from '../components/MinhaSenha.vue'
</script>

<template>
  <h1>Minha senha</h1>
  <MinhaSenha />
  <RouterLink to="/">Voltar ao início</RouterLink>
</template>
