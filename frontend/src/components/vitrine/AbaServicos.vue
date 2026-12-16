<script setup>
import { computed, ref } from 'vue'
import { textoPreco } from '../../utils/vitrine'
import Chave from '../Chave.vue'

const props = defineProps({ v: { type: Object, required: true }, planoMaior: Boolean })
defineEmits(['ver-planos'])

const gravando = ref(false), erro = ref({ id: null, texto: '' })   // id 0 = erro dos botões de todos
const semVaga = computed(() => props.v.config.uso.itens.restantes === 0)
const ocultos = computed(() => props.v.servicos.filter((s) => !s.na_vitrine))
const visiveis = computed(() => props.v.servicos.filter((s) => s.na_vitrine))

// As chaves só mudam com a resposta da API: se passar do limite, ela recusa tudo e nada muda na tela.
async function marcar(servicos, valor, id = 0) {
  erro.value = { id: null, texto: '' }; gravando.value = true
  try { await props.v.marcarServicos(servicos.map((s) => s.id), valor) }
  catch (e) { erro.value = { id, texto: e.message } } finally { gravando.value = false }
}
</script>

<template>
  <section>
    <p v-if="semVaga" class="limite" role="status">
      Limite do seu plano: {{ v.config.uso.itens.limite }} itens.
      <button v-if="planoMaior" type="button" class="chip" @click="$emit('ver-planos')">Ver planos</button>
    </p>
    <div v-if="v.servicos.length" class="acoes">
      <button type="button" class="btn sec" :disabled="gravando || !ocultos.length || semVaga" @click="marcar(ocultos, true)">Mostrar todos</button>
      <button type="button" class="btn sec" :disabled="gravando || !visiveis.length" @click="marcar(visiveis, false)">Ocultar todos</button>
    </div>
    <div v-if="erro.id === 0" class="erro" role="alert">{{ erro.texto }}</div>

    <ul class="lista">
      <li v-for="s in v.servicos" :key="s.id">
        <div class="dados">
          <strong>{{ s.nome }}</strong><br />
          <span class="mudo">{{ textoPreco(s.preco) }}</span>
          <div v-if="erro.id === s.id" class="erro" role="alert">{{ erro.texto }}</div>
        </div>
        <Chave rotulo="Mostrar na vitrine" :nome="`Mostrar ${s.nome} na vitrine`" :ligada="s.na_vitrine"
          :desabilitada="gravando || (!s.na_vitrine && semVaga)" @alternar="marcar([s], !s.na_vitrine, s.id)" />
      </li>
    </ul>
    <p v-if="!v.servicos.length" class="vazio">Nenhum serviço ativo cadastrado.</p>
    <RouterLink to="/servicos">Cadastrar ou editar serviços</RouterLink>
  </section>
</template>

<style scoped>
.limite { margin: 0 0 .75rem; font-size: .9rem; font-weight: 600 }
.acoes { margin-bottom: .75rem }
.acoes .btn { min-height: 44px }
.acoes .btn:disabled { cursor: not-allowed }
.dados { min-width: 0; overflow-wrap: anywhere }
.dados .erro { margin: .5rem 0 0 }
.lista .chave { flex: none; max-width: 8.5rem; text-align: left }
@media (min-width: 768px) { .lista .chave { max-width: none } }
</style>
