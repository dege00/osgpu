<script setup>
// Aparência do topo da vitrine. Só o plano Completo edita (o servidor confere); nos outros, é o convite para o upgrade.
import { computed, onBeforeUnmount, ref } from 'vue'
import { ImagePlus } from 'lucide-vue-next'
import { auth, temRecurso } from '../../api'
import { hexValido, PADRAO_TEMA } from '../../utils/cores'
import { comprimirImagem } from '../../utils/imagem'
import { urlMidia } from '../../utils/midia'
import AvisoUpgrade from '../AvisoUpgrade.vue'
import Chave from '../Chave.vue'

const props = defineProps({ v: { type: Object, required: true } })

const liberado = computed(() => temRecurso('administracao'))
const cor = ref(props.v.config.cor_topo), fundoBranco = ref(props.v.config.logo_fundo_branco)   // cor vazia = a do tema
const corDoTema = computed(() => {
  const doTema = auth.user?.loja?.tema?.cor_menu
  return hexValido(doTema) ? doTema : PADRAO_TEMA.cor_menu
})
const erro = ref(''), erroCapa = ref(''), salvo = ref(false), etapa = ref(''), progresso = ref(0)

// Capa: a escolha (ou a remoção) só vale ao salvar.
const novaCapa = ref(null), previa = ref(''), remover = ref(false), lendo = ref(false), campo = ref(null)
const capaVisivel = computed(() => previa.value || (!remover.value && urlMidia(props.v.config.capa)) || '')

function trocarPrevia(arquivo) {
  if (previa.value) URL.revokeObjectURL(previa.value)
  novaCapa.value = arquivo
  previa.value = arquivo ? URL.createObjectURL(arquivo) : ''
}
onBeforeUnmount(() => trocarPrevia(null))

async function escolherCapa(e) {
  const arquivo = e.target.files[0]
  e.target.value = ''                  // permite escolher o mesmo arquivo de novo
  if (!arquivo) return
  erroCapa.value = ''; salvo.value = false; lendo.value = true
  try {
    trocarPrevia(await comprimirImagem(arquivo, { maxLado: 1600, qualidade: 0.85 }))
    remover.value = false
  } catch { erroCapa.value = 'Não consegui abrir esta imagem. Envie em JPG ou PNG.' } finally { lendo.value = false }
}
function tirarCapa() {
  erroCapa.value = ''; salvo.value = false
  trocarPrevia(null)
  remover.value = !!props.v.config.capa
}

async function salvar() {
  erro.value = ''; salvo.value = false; progresso.value = 0; etapa.value = 'Salvando…'
  let corSalva = false
  try {
    await props.v.salvarConfig({ cor_topo: cor.value, logo_fundo_branco: fundoBranco.value })
    corSalva = true
    if (novaCapa.value) {
      etapa.value = 'Enviando a capa…'
      await props.v.enviarCapa(novaCapa.value, (pct) => { progresso.value = pct })
    } else if (remover.value) {
      await props.v.removerCapa()
    }
    trocarPrevia(null)
    remover.value = false
    salvo.value = true
  } catch (e) {
    const motivo = e.message.replace(/^(capa|cor_topo): /, '')
    erro.value = corSalva ? `A cor e o fundo da logo foram salvos, mas a capa não: ${motivo}` : motivo
  } finally { etapa.value = '' }
}
</script>

<template>
  <AvisoUpgrade v-if="!liberado" class="card" titulo="Aparência" :vantagens="[]"
    disponivel="Deixe o catálogo com a sua marca: logo, cor e banner de capa. Disponível no plano Completo." />

  <form v-else class="card" @submit.prevent="salvar">
    <h2>Aparência</h2>

    <label for="cor-topo">Cor do topo</label>
    <div class="cor">
      <input id="cor-topo" type="color" :value="cor || corDoTema" :disabled="!!etapa" @input="cor = $event.target.value; salvo = false" />
      <button v-if="cor" type="button" class="btn sec" :disabled="!!etapa" @click="cor = ''; salvo = false">Usar a cor padrão</button>
      <span v-else class="mudo">Usando a cor padrão da loja</span>
    </div>

    <p class="rotulo">Capa (opcional)</p>
    <img v-if="capaVisivel" class="capa" :src="capaVisivel" alt="Capa da vitrine" />
    <p class="mudo dica">Aparece no fundo do topo, um pouco escurecida. Fica melhor com imagem deitada, tipo 1600 x 600.</p>
    <div class="botoes">
      <input ref="campo" type="file" accept="image/*" hidden @change="escolherCapa" />
      <button type="button" class="btn sec" :disabled="lendo || !!etapa" @click="campo.click()">
        <ImagePlus :size="18" aria-hidden="true" />{{ lendo ? 'Preparando a imagem…' : capaVisivel ? 'Trocar capa' : 'Adicionar capa' }}
      </button>
      <button v-if="capaVisivel" type="button" class="btn perigo" :disabled="lendo || !!etapa" @click="tirarCapa">Remover capa</button>
    </div>
    <div v-if="erroCapa" class="erro" role="alert">{{ erroCapa }}</div>

    <Chave :ligada="fundoBranco" rotulo="Fundo branco atrás da logo" :desabilitada="!!etapa" @alternar="fundoBranco = !fundoBranco; salvo = false" />
    <p class="mudo dica">Ligue se a sua logo for escura e sumir no fundo.</p>

    <div v-if="erro" class="erro" role="alert">{{ erro }}</div>
    <div class="acoes">
      <button class="btn" :disabled="lendo || !!etapa">{{ etapa ? (progresso ? `${etapa} ${progresso}%` : etapa) : 'Salvar aparência' }}</button>
      <span class="salvo" role="status">{{ salvo ? 'Salvo. Confira em “Ver como cliente”, no alto da página.' : '' }}</span>
    </div>
  </form>
</template>

<style scoped>
.cor { display: flex; flex-wrap: wrap; align-items: center; gap: .6rem; margin-bottom: 1rem }
.cor input { flex: none; width: 64px; height: 44px; margin: 0; padding: .15rem; cursor: pointer }
.cor .btn, .botoes .btn, .acoes .btn { min-height: 44px }
.rotulo { margin: 0 0 .35rem; font-weight: 600; font-size: .9rem }
.capa { display: block; width: 100%; max-width: 480px; aspect-ratio: 8 / 3; margin-bottom: .5rem; border: 1px solid var(--linha); border-radius: 10px; object-fit: cover }
.dica { margin: 0 0 .75rem }
.botoes { display: flex; flex-wrap: wrap; gap: .5rem; margin-bottom: .75rem }
.botoes .btn { display: inline-flex; align-items: center; gap: .4rem }
.btn:disabled { cursor: not-allowed }
.acoes { align-items: center }
.salvo { color: var(--acento-texto); font-weight: 600 }
</style>
