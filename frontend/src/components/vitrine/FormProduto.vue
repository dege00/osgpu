<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { Camera } from 'lucide-vue-next'
import { auth } from '../../api'
import { comprimirImagem } from '../../utils/imagem'
import { urlMidia } from '../../utils/midia'
import { lerPreco, precoParaCampo, semAcento, textoPreco } from '../../utils/vitrine'
import Folha from '../Folha.vue'

const props = defineProps({ v: { type: Object, required: true }, produto: { type: Object, default: null } })
const emit = defineEmits(['fechar'])   // fechar(gravou): true se algo foi gravado

const atual = ref(props.produto)       // depois de criar, guarda o produto salvo (a foto pode ter falhado)
const f = reactive({
  nome: props.produto?.nome || '', preco: precoParaCampo(props.produto?.preco), categoria: props.produto?.categoria || '',
  descricao: props.produto?.descricao || '', mensagem: props.produto?.mensagem || '',
})
const erro = ref(''), erroFoto = ref(''), etapa = ref(''), progresso = ref(0), gravou = ref(false)

// Foto: a escolha (ou a remoção) só vale ao salvar.
const novaFoto = ref(null), previa = ref(''), remover = ref(false), lendoFoto = ref(false), campoFoto = ref(null)
const fotoVisivel = computed(() => previa.value || (!remover.value && urlMidia(atual.value?.foto)) || '')
const semVagaFoto = computed(() => props.v.config.uso.fotos.restantes === 0 && !atual.value?.foto)

function trocarPrevia(arquivo) {
  if (previa.value) URL.revokeObjectURL(previa.value)
  novaFoto.value = arquivo
  previa.value = arquivo ? URL.createObjectURL(arquivo) : ''
}
onBeforeUnmount(() => trocarPrevia(null))

async function escolherFoto(e) {
  const arquivo = e.target.files[0]
  e.target.value = ''                  // permite escolher o mesmo arquivo de novo
  if (!arquivo) return
  erroFoto.value = ''; lendoFoto.value = true
  try {
    // Reduz antes de enviar: internet lenta e fotos enormes do celular.
    trocarPrevia(await comprimirImagem(arquivo, { maxLado: 1200, qualidade: 0.85 }))
    remover.value = false
  } catch { erroFoto.value = 'Não consegui abrir esta foto. Envie em JPG ou PNG.' } finally { lendoFoto.value = false }
}
function tirarFoto() {
  erroFoto.value = ''
  trocarPrevia(null)
  remover.value = !!atual.value?.foto
}

// Categorias já usadas na loja, uma grafia para cada ("Películas" e "peliculas" são a mesma).
const categorias = computed(() => {
  const mapa = new Map()
  for (const { categoria } of props.v.produtos) if (categoria && !mapa.has(semAcento(categoria))) mapa.set(semAcento(categoria), categoria)
  return mapa
})
const sugestoes = computed(() => {
  const digitado = semAcento(f.categoria)
  return [...categorias.value].filter(([chave]) => chave.includes(digitado) && chave !== digitado).map(([, nome]) => nome).slice(0, 8)
})

const precoLido = computed(() => lerPreco(f.preco))
// Mesma regra do servidor (backend/core/vitrine.py, mensagem_do_item).
const exemplo = computed(() => {
  const inicio = f.mensagem.trim() || props.v.config.saudacao || `Olá! Vi no catálogo da ${auth.user?.loja?.nome}:`
  return `${inicio} ${f.nome.trim() || 'Nome do produto'} – ${textoPreco(precoLido.value)}`
})

async function salvar() {
  erro.value = ''
  if (precoLido.value === undefined) { erro.value = 'Preço inválido. Use, por exemplo, 30 ou 1.234,56.'; return }
  let produtoSalvo = false
  etapa.value = 'Salvando…'
  try {
    atual.value = await props.v.salvarProduto(atual.value?.id, {
      nome: f.nome, preco: precoLido.value, descricao: f.descricao, mensagem: f.mensagem,
      categoria: categorias.value.get(semAcento(f.categoria)) || f.categoria,
    })
    produtoSalvo = gravou.value = true
    if (novaFoto.value) {
      progresso.value = 0; etapa.value = 'Enviando a foto…'
      atual.value = await props.v.enviarFoto(atual.value.id, novaFoto.value, (pct) => { progresso.value = pct })
    } else if (remover.value) {
      atual.value = await props.v.removerFoto(atual.value.id)
    }
    emit('fechar', true)
  } catch (e) {
    const motivo = e.message.replace(/^foto: /, '')
    erro.value = produtoSalvo ? `O produto foi salvo, mas a foto não: ${motivo}` : motivo
  } finally { etapa.value = '' }
}
</script>

<template>
  <Folha :titulo="produto ? 'Editar produto' : 'Novo produto'" :travada="!!etapa" @fechar="emit('fechar', gravou)">
    <form @submit.prevent="salvar">
      <div class="foto">
        <img v-if="fotoVisivel" :src="fotoVisivel" alt="Foto do produto" />
        <div class="lado">
          <input ref="campoFoto" type="file" accept="image/*" hidden @change="escolherFoto" />
          <button type="button" class="btn sec" :disabled="lendoFoto || !!etapa || semVagaFoto" @click="campoFoto.click()">
            <Camera :size="18" aria-hidden="true" />{{ lendoFoto ? 'Preparando a foto…' : fotoVisivel ? 'Trocar foto' : 'Adicionar foto' }}
          </button>
          <button v-if="fotoVisivel" type="button" class="btn perigo" :disabled="lendoFoto || !!etapa" @click="tirarFoto">Remover foto</button>
          <p v-if="semVagaFoto" class="mudo">Limite do seu plano: {{ v.config.uso.fotos.limite }} fotos</p>
        </div>
      </div>
      <div v-if="erroFoto" class="erro" role="alert">{{ erroFoto }}</div>

      <label>Nome<input v-model="f.nome" required maxlength="80" /></label>
      <label>Preço (R$)<input v-model="f.preco" inputmode="decimal" autocomplete="off" placeholder="Vazio aparece como “Consulte”" /></label>
      <label>Categoria<input v-model="f.categoria" maxlength="40" autocomplete="off" placeholder="Ex.: Capas" /></label>
      <div v-if="sugestoes.length" class="sugestoes" role="group" aria-label="Categorias já usadas">
        <button v-for="c in sugestoes" :key="c" type="button" class="chip" @click="f.categoria = c">{{ c }}</button>
      </div>
      <label>Descrição (opcional)<textarea v-model="f.descricao" maxlength="300"></textarea></label>

      <details>
        <summary>Mais opções</summary>
        <label>Mensagem própria do WhatsApp (opcional)<input v-model="f.mensagem" maxlength="300" /></label>
        <p class="mudo">É o começo da mensagem que o cliente envia ao tocar neste produto. Fica assim:</p>
        <p class="exemplo">{{ exemplo }}</p>
      </details>

      <div v-if="erro" class="erro" role="alert">{{ erro }}</div>
      <div v-if="novaFoto && etapa" class="barra" role="progressbar" aria-label="Envio da foto" :aria-valuenow="progresso" aria-valuemin="0" aria-valuemax="100">
        <div :style="{ width: progresso + '%' }"></div>
      </div>
      <div class="acoes">
        <button class="btn" :disabled="!!etapa || lendoFoto">{{ etapa ? (novaFoto && progresso ? `${etapa} ${progresso}%` : etapa) : 'Salvar' }}</button>
        <button type="button" class="btn sec" :disabled="!!etapa" @click="emit('fechar', gravou)">Cancelar</button>
      </div>
    </form>
  </Folha>
</template>

<style scoped>
.foto { display: flex; align-items: center; gap: .75rem; margin-bottom: 1rem }
.foto img { flex: none; width: 96px; height: 96px; border: 1px solid var(--linha); border-radius: 10px; object-fit: cover }
.lado { display: flex; flex-direction: column; align-items: flex-start; gap: .4rem }
.lado p { margin: 0 }
.lado .btn { display: inline-flex; align-items: center; gap: .4rem; min-height: 44px }
.btn:disabled { cursor: not-allowed }
.sugestoes { display: flex; flex-wrap: wrap; gap: .4rem; margin: -.25rem 0 .75rem }
.sugestoes .chip { min-height: 36px; max-width: 100%; overflow: hidden; text-overflow: ellipsis }
details { margin-bottom: 1rem }
summary { padding: .6rem 0; font-weight: 600; font-size: .9rem; cursor: pointer }
details p { margin: 0 0 .4rem }
.exemplo { padding: .6rem .8rem; border-radius: 10px; background: var(--b-base-bg); color: var(--b-base-fg); font-size: .9rem; overflow-wrap: anywhere }
.barra { height: .5rem; margin-bottom: .75rem; border-radius: 99px; background: var(--linha); overflow: hidden }
.barra div { height: 100%; background: var(--acento) }
.acoes .btn { min-height: 44px }
</style>
