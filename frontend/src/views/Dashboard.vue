<script setup>
import { computed, onMounted, ref } from 'vue'
import { api, auth, brl, limiteOsAtingido, mensagemLimiteOs, pode, STATUS, temRecurso } from '../api'
const d = ref(null), erro = ref('')
onMounted(async () => { try { d.value = await api('/dashboard/') } catch (e) { erro.value = e.message } })
const etapas = ['em_analise', 'aguardando_peca', 'em_servico', 'finalizado']
// Contador de OS do mês: só para loja com limite (o completo sem limite não vê).
const usoOs = computed(() => {
  const uso = auth.user?.loja?.uso_os
  if (uso?.limite == null) return null
  return { ...uso, pct: Math.min(100, Math.round((uso.usadas / uso.limite) * 100)) }
})
</script>
<template>
  <!-- Sem saudação; o título fica só para leitores de tela. -->
  <h1 class="sr-only">Início</h1>
  <div v-if="pode('os.criar')" class="topo" style="justify-content:flex-end">
    <RouterLink v-if="!limiteOsAtingido()" class="btn" to="/os/nova">Nova OS</RouterLink>
    <button v-else class="btn" type="button" disabled style="cursor:not-allowed">Nova OS</button>
  </div>
  <div v-if="pode('os.criar') && limiteOsAtingido()" class="erro" role="status">{{ mensagemLimiteOs() }}</div>
  <div v-if="erro" class="erro">{{ erro }}</div>
  <div v-if="usoOs" class="card">
    <strong>{{ usoOs.usadas }} de {{ usoOs.limite }} OS este mês</strong>
    <div role="progressbar" :aria-valuenow="usoOs.usadas" aria-valuemin="0" :aria-valuemax="usoOs.limite"
      style="height:.5rem;border-radius:999px;background:var(--linha);overflow:hidden;margin-top:.4rem">
      <div :style="{ width: usoOs.pct + '%', height: '100%', background: usoOs.pct >= 100 ? 'var(--alerta)' : 'var(--acento)' }"></div>
    </div>
  </div>
  <template v-if="d">
    <div class="grade">
      <div class="num destaque"><b>{{ d.abertas }}</b><span>aparelhos na bancada</span></div>
      <RouterLink v-for="s in etapas" :key="s" :to="{ path: '/os', query: { status: s } }" class="num" style="text-decoration:none;color:inherit">
        <b>{{ d.por_status[s] }}</b><span>{{ STATUS[s] }}</span>
      </RouterLink>
    </div>
    <div v-if="d.saldo_mes !== undefined" class="grade">
      <div class="num"><b>{{ brl(d.entradas_mes) }}</b><span>entradas no mês</span></div>
      <div class="num"><b>{{ brl(d.saidas_mes) }}</b><span>saídas no mês</span></div>
      <div class="num"><b>{{ brl(d.saldo_mes) }}</b><span>saldo do mês</span></div>
      <div class="num"><b>{{ brl(d.a_receber) }}</b><span>a receber (finalizadas)</span></div>
    </div>
    <RouterLink v-if="d.estoque_baixo" to="/estoque" class="card" style="display:block;text-decoration:none;color:var(--alerta)">
      {{ d.estoque_baixo }} peça(s) com estoque baixo. Ver estoque.
    </RouterLink>
  </template>
  <!-- Sem a tela Ajustes (plano grátis), a troca da própria senha fica aqui. -->
  <p v-if="!temRecurso('administracao')"><RouterLink to="/senha">Trocar minha senha</RouterLink></p>
</template>
