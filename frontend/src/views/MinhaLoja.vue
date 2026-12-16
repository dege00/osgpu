<script setup>
import { computed, onMounted, ref } from 'vue'
import { auth, temRecurso } from '../api'
import { useVitrine } from '../composables/useVitrine'
import AvisoUpgrade from '../components/AvisoUpgrade.vue'
import Folha from '../components/Folha.vue'
import AbaConfiguracoes from '../components/vitrine/AbaConfiguracoes.vue'
import AbaProdutos from '../components/vitrine/AbaProdutos.vue'
import AbaServicos from '../components/vitrine/AbaServicos.vue'
import CartaoTopo from '../components/vitrine/CartaoTopo.vue'

const ABAS = { produtos: 'Produtos', servicos: 'Serviços', configuracoes: 'Configurações' }
const TELAS = { produtos: AbaProdutos, servicos: AbaServicos, configuracoes: AbaConfiguracoes }

const temVitrine = computed(() => temRecurso('vitrine'))
const planoMaior = computed(() => auth.user?.loja?.plano !== 'completo')
const v = useVitrine()
const aba = ref('produtos'), erro = ref(''), pronto = ref(false), verPlanos = ref(false), abas = ref(null)

async function carregar() {
  erro.value = ''
  try { await v.carregar(); pronto.value = true } catch (e) { erro.value = e.message }
}
onMounted(() => { if (temVitrine.value) carregar() })

function irPara(nova) {
  aba.value = nova
  abas.value?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <h1>Minha Loja</h1>

  <AvisoUpgrade v-if="!temVitrine" class="card" titulo="Tenha sua vitrine no Instagram"
    :vantagens="['Catálogo com a sua logo e as cores da loja', 'Um link só para colocar na bio',
      'O cliente toca no item e chama no seu WhatsApp', 'Produtos e serviços com foto e preço']"
    disponivel="Disponível nos planos Básico e Completo" />

  <template v-else>
    <div v-if="erro" class="erro" role="alert">{{ erro }} <button type="button" class="chip" @click="carregar">Tentar de novo</button></div>
    <p v-else-if="!pronto" class="vazio">Carregando…</p>

    <template v-if="pronto">
      <CartaoTopo :v="v" @ir="irPara" />
      <div ref="abas" class="filtros abas" role="group" aria-label="Partes da vitrine">
        <button v-for="(t, k) in ABAS" :key="k" type="button" class="chip" :class="{ on: aba === k }" :aria-pressed="aba === k" @click="aba = k">{{ t }}</button>
      </div>
      <!-- KeepAlive: trocar de aba não perde o que foi digitado em Configurações. -->
      <KeepAlive>
        <component :is="TELAS[aba]" :v="v" :plano-maior="planoMaior" @ver-planos="verPlanos = true" />
      </KeepAlive>
    </template>

    <Folha v-if="verPlanos" titulo="Planos" @fechar="verPlanos = false">
      <AvisoUpgrade titulo="Aumente sua vitrine" :vantagens="['Itens sem limite', 'Até 80 produtos com foto']"
        disponivel="Disponível no plano Completo" />
    </Folha>
  </template>
</template>

<style scoped>
/* Margem: a barra do topo do celular é fixa e cobriria as abas ao rolar até elas. */
.abas { scroll-margin-top: 4.5rem }
.abas .chip { min-height: 44px }
</style>
