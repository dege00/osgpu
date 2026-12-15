<script setup>
// Cartão "Minha senha": usado em Ajustes e na tela /senha (lojas sem Ajustes, como o plano grátis).
// A troca da própria senha vale em qualquer plano.
import { reactive, ref } from 'vue'
import { api, setSession } from '../api'

const senha = reactive({ atual: '', nova: '', confirma: '' })
const senhaErro = ref(''), senhaMsg = ref(''), trocando = ref(false)

async function trocarSenha() {
  senhaErro.value = ''; senhaMsg.value = ''
  if (senha.nova !== senha.confirma) { senhaErro.value = 'A confirmação não confere com a nova senha.'; return }
  trocando.value = true
  try {
    const t = await api('/auth/trocar-senha/', { method: 'POST', body: { senha_atual: senha.atual, nova_senha: senha.nova } })
    setSession({ access: t.access, refresh: t.refresh })  // mantém esta sessão ativa com o par novo
    senhaMsg.value = 'Senha alterada com sucesso.'
    senha.atual = senha.nova = senha.confirma = ''
  } catch (e) { senhaErro.value = e.message } finally { trocando.value = false }
}
</script>

<template>
  <form class="card" @submit.prevent="trocarSenha">
    <h2>Minha senha</h2>
    <div v-if="senhaErro" class="erro" role="alert">{{ senhaErro }}</div>
    <div v-if="senhaMsg" class="card" role="status">{{ senhaMsg }}</div>
    <label>Senha atual<input v-model="senha.atual" type="password" autocomplete="current-password" required /></label>
    <label>Nova senha<input v-model="senha.nova" type="password" autocomplete="new-password" required /></label>
    <label>Confirmar nova senha<input v-model="senha.confirma" type="password" autocomplete="new-password" required /></label>
    <button class="btn" :disabled="trocando">{{ trocando ? 'Alterando…' : 'Alterar senha' }}</button>
  </form>
</template>
