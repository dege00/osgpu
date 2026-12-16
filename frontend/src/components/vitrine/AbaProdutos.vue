<script setup>
import { computed, reactive, ref } from 'vue'
import { Image, Pencil, Trash2 } from 'lucide-vue-next'
import { textoPreco } from '../../utils/vitrine'
import { urlMidia } from '../../utils/midia'
import Chave from '../Chave.vue'
import Folha from '../Folha.vue'
import FormProduto from './FormProduto.vue'

const props = defineProps({ v: { type: Object, required: true }, planoMaior: Boolean })
defineEmits(['ver-planos'])

const uso = computed(() => props.v.config.uso)
const semVagaItem = computed(() => uso.value.itens.restantes === 0)
const semVagaFoto = computed(() => uso.value.fotos.restantes === 0)

const limite = computed(() => [
  semVagaItem.value && `${uso.value.itens.limite} itens`, semVagaFoto.value && `${uso.value.fotos.limite} fotos`,
].filter(Boolean).join(' e '))

const form = ref(null)        // null = fechado; { produto } = aberto (produto null = novo)
const excluindo = ref(null), ocupado = ref(false), erroExcluir = ref('')
const gravando = ref(0), erroItem = reactive({ id: 0, texto: '' })

function fecharForm(gravou) {
  form.value = null
  if (gravou) props.v.reordenar()
}

async function alternar(p, campo) {
  erroItem.id = 0; gravando.value = p.id
  try { await props.v.salvarProduto(p.id, { [campo]: !p[campo] }) }
  catch (e) { Object.assign(erroItem, { id: p.id, texto: e.message }) } finally { gravando.value = 0 }
}

async function excluir() {
  erroExcluir.value = ''; ocupado.value = true
  try { await props.v.excluirProduto(excluindo.value.id); excluindo.value = null }
  catch (e) { erroExcluir.value = e.message } finally { ocupado.value = false }
}
</script>

<template>
  <section>
    <div class="topo">
      <button type="button" class="btn novo" :disabled="semVagaItem" @click="form = { produto: null }">+ Produto</button>
      <p v-if="limite" class="limite" role="status">
        Limite do seu plano: {{ limite }}
        <button v-if="planoMaior" type="button" class="chip" @click="$emit('ver-planos')">Ver planos</button>
      </p>
    </div>

    <ul class="lista">
      <li v-for="p in v.produtos" :key="p.id">
        <div class="linha">
          <img v-if="p.foto" :src="urlMidia(p.foto)" alt="" loading="lazy" class="mini" />
          <div v-else class="mini" aria-hidden="true"><Image :size="22" :stroke-width="1.5" /></div>
          <div class="dados">
            <strong>{{ p.nome }}</strong>
            <span class="mudo">{{ textoPreco(p.preco) }}<template v-if="p.categoria"> · {{ p.categoria }}</template></span>
            <span v-if="!p.mostrar || p.esgotado || p.destaque" class="selos">
              <span v-if="!p.mostrar" class="badge cancelado">Oculto</span>
              <span v-if="p.esgotado" class="badge aguardando_peca">Esgotado</span>
              <span v-if="p.destaque" class="badge em_analise">Destaque</span>
            </span>
          </div>
          <button type="button" class="icone" :aria-label="`Editar ${p.nome}`" title="Editar" @click="form = { produto: p }"><Pencil :size="18" aria-hidden="true" /></button>
          <button type="button" class="icone" :aria-label="`Excluir ${p.nome}`" title="Excluir" @click="erroExcluir = ''; excluindo = p"><Trash2 :size="18" aria-hidden="true" /></button>
        </div>
        <div class="chaves">
          <Chave rotulo="Mostrar" :nome="`Mostrar ${p.nome}`" :ligada="p.mostrar" :desabilitada="gravando === p.id || (!p.mostrar && semVagaItem)" @alternar="alternar(p, 'mostrar')" />
          <Chave rotulo="Esgotado" :nome="`${p.nome} esgotado`" :ligada="p.esgotado" :desabilitada="gravando === p.id" @alternar="alternar(p, 'esgotado')" />
          <Chave rotulo="Destaque" :nome="`${p.nome} em destaque`" :ligada="p.destaque" :desabilitada="gravando === p.id" @alternar="alternar(p, 'destaque')" />
        </div>
        <div v-if="erroItem.id === p.id" class="erro" role="alert">{{ erroItem.texto }}</div>
      </li>
    </ul>
    <p v-if="!v.produtos.length" class="vazio">Nenhum produto ainda. Toque em “+ Produto” para começar.</p>

    <FormProduto v-if="form" :v="v" :produto="form.produto" @fechar="fecharForm" />

    <Folha v-if="excluindo" titulo="Excluir produto?" :travada="ocupado" @fechar="excluindo = null">
      <div v-if="erroExcluir" class="erro" role="alert">{{ erroExcluir }}</div>
      <p class="pergunta">“{{ excluindo.nome }}” e a foto dele serão apagados. Para só tirar da vitrine, desligue “Mostrar”.</p>
      <div class="acoes">
        <button type="button" class="btn perigo" :disabled="ocupado" @click="excluir">{{ ocupado ? 'Excluindo…' : 'Excluir' }}</button>
        <button type="button" class="btn sec" :disabled="ocupado" @click="excluindo = null">Cancelar</button>
      </div>
    </Folha>
  </section>
</template>

<style scoped>
.novo { min-height: 44px }
.novo:disabled { cursor: not-allowed }
.limite { margin: 0; font-size: .9rem; font-weight: 600 }
.lista li { display: block; padding: .75rem .75rem .25rem }
.linha { display: flex; align-items: center; gap: .6rem }
.mini { display: grid; place-items: center; flex: none; width: 56px; height: 56px; border-radius: 8px; object-fit: cover; background: var(--b-base-bg); color: var(--mudo) }
.dados { display: flex; flex: 1; flex-direction: column; min-width: 0; overflow-wrap: anywhere }
.selos { display: flex; flex-wrap: wrap; gap: .25rem; margin-top: .2rem }
.icone { display: grid; place-items: center; flex: none; width: 40px; height: 44px; border: 0; border-radius: 8px; background: none; color: var(--mudo); cursor: pointer }
.icone:hover { color: var(--ink) }
.chaves { display: flex; flex-wrap: wrap; justify-content: space-between; column-gap: .25rem; margin-top: .25rem }
.pergunta { margin: 0 0 1rem; overflow-wrap: anywhere }
@media (min-width: 768px) { .chaves { justify-content: flex-start; column-gap: 1.75rem } }
</style>
