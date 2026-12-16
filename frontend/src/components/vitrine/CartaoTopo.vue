<script setup>
import { computed, ref } from 'vue'
import { Copy, Eye, QrCode, Share2 } from 'lucide-vue-next'
import { api, auth } from '../../api'
import { copiar } from '../../utils/vitrine'
import Chave from '../Chave.vue'
import Folha from '../Folha.vue'

const props = defineProps({ v: { type: Object, required: true } })
const emit = defineEmits(['ir'])

const erro = ref(null), msg = ref(''), salvando = ref(false), previa = ref(''), qr = ref('')
const config = computed(() => props.v.config)
const link = computed(() => config.value.link)
const vazia = computed(() => !props.v.produtos.length && !config.value.uso.itens.usados)
// Erros que se resolvem na aba Configurações.
const temAtalho = computed(() => ['sem_apelido', 'whatsapp_vitrine'].includes(erro.value?.code))

const texto = ({ usados, limite }, um, varios) =>
  limite === null ? `${usados} ${usados === 1 ? um : varios} (sem limite)` : `${usados} de ${limite} ${varios}`
const uso = computed(() => {
  const { itens, fotos } = config.value.uso
  return {
    texto: `${texto(itens, 'item', 'itens')} · ${texto(fotos, 'foto', 'fotos')}`,
    barras: [['Itens', itens], ['Fotos', fotos]].filter(([, u]) => u.limite !== null)
      .map(([nome, u]) => ({ nome, ...u, pct: Math.min(100, Math.round((u.usados / u.limite) * 100)) })),
  }
})

function limpar() { erro.value = null; msg.value = ''; previa.value = '' }

async function publicar() {
  limpar(); salvando.value = true
  try { await props.v.salvarConfig({ publicada: !config.value.publicada }) }
  catch (e) { erro.value = e } finally { salvando.value = false }
}

async function copiarLink() {
  limpar()
  msg.value = (await copiar(link.value)) ? 'Link copiado.' : `Copie o link: ${link.value}`
}

async function compartilhar() {
  if (!navigator.share) return copiarLink()
  limpar()
  try { await navigator.share({ title: auth.user?.loja?.nome, url: link.value }) }
  catch (e) { if (e.name !== 'AbortError') await copiarLink() }
}

async function verComoCliente() {
  limpar()
  // A aba abre já no clique (depois de esperar a API, o navegador barraria); o endereço vem em seguida.
  const aba = window.open('', '_blank')
  if (aba) aba.opener = null
  try {
    const endereco = new URL((await api('/vitrine/previa/')).link, location.origin).href
    if (aba && !aba.closed) aba.location.replace(endereco)
    else previa.value = endereco
  } catch (e) { aba?.close(); erro.value = e }
}

async function abrirQr() {
  limpar()
  try {
    const { toDataURL } = await import('qrcode')
    qr.value = await toDataURL(link.value, { width: 1024, margin: 4, errorCorrectionLevel: 'M' })
  } catch { erro.value = new Error('Não foi possível gerar o QR Code. Tente de novo.') }
}
</script>

<template>
  <section class="card">
    <div class="topo">
      <div>
        <span class="badge" :class="{ finalizado: config.publicada }">{{ config.publicada ? 'Publicada' : 'Não publicada' }}</span>
        <p class="mudo">{{ config.publicada ? 'Quem tem o link vê sua vitrine.' : 'Só você vê sua vitrine, pela prévia.' }}</p>
      </div>
      <Chave :ligada="config.publicada" rotulo="Publicar" nome="Publicar vitrine" :desabilitada="salvando" @alternar="publicar" />
    </div>

    <div v-if="erro" class="erro" role="alert">
      {{ erro.message }}
      <button v-if="temAtalho" type="button" class="chip" @click="emit('ir', 'configuracoes')">Abrir Configurações</button>
    </div>

    <p v-if="link" class="link">{{ link }}</p>
    <p v-else class="mudo">Sua loja ainda não tem um endereço próprio. Fale com o suporte para criar o seu.</p>
    <div class="botoes">
      <button type="button" class="btn sec" :disabled="!link" @click="copiarLink"><Copy :size="18" aria-hidden="true" />Copiar</button>
      <button type="button" class="btn sec" :disabled="!link" @click="compartilhar"><Share2 :size="18" aria-hidden="true" />Compartilhar</button>
      <button type="button" class="btn sec" :disabled="!link" @click="verComoCliente"><Eye :size="18" aria-hidden="true" />Ver como cliente</button>
      <button type="button" class="btn sec" :disabled="!link" @click="abrirQr"><QrCode :size="18" aria-hidden="true" />QR Code</button>
    </div>
    <p class="aviso" role="status">
      {{ msg }}
      <template v-if="previa">O navegador bloqueou a nova aba. <a :href="previa" target="_blank" rel="noopener">Abrir a prévia</a></template>
    </p>

    <strong class="uso">{{ uso.texto }}</strong>
    <div class="barras">
      <div v-for="b in uso.barras" :key="b.nome" class="barra" role="progressbar" :aria-label="b.nome" :aria-valuenow="b.usados"
        aria-valuemin="0" :aria-valuemax="b.limite">
        <div :style="{ width: b.pct + '%', background: b.pct >= 100 ? 'var(--alerta)' : 'var(--acento)' }"></div>
      </div>
    </div>

    <ol v-if="vazia" class="guia">
      <li><button type="button" @click="emit('ir', 'servicos')">Escolha os serviços</button></li>
      <li><button type="button" @click="emit('ir', 'produtos')">Adicione produtos</button></li>
      <li>Publique e cole o link na bio do Instagram</li>
    </ol>

    <Folha v-if="qr" titulo="QR Code da vitrine" @fechar="qr = ''">
      <img class="qr" :src="qr" :alt="`QR Code do endereço ${link}`" />
      <p class="mudo">Imprima e deixe no balcão: o cliente aponta a câmera e vê sua vitrine.</p>
      <a class="btn" :href="qr" :download="`qrcode-${auth.user?.loja?.slug || 'vitrine'}.png`">Baixar PNG</a>
    </Folha>
  </section>
</template>

<style scoped>
.topo { flex-wrap: nowrap; align-items: flex-start; margin-bottom: .75rem }
.topo .chave { flex: none; margin-top: -.6rem }
.topo p { margin: .3rem 0 0 }
.link { margin: 0 0 .6rem; font-weight: 600; overflow-wrap: anywhere }
.botoes { display: grid; grid-template-columns: 1fr 1fr; gap: .5rem; margin-top: .6rem }
.botoes .btn { display: flex; align-items: center; justify-content: center; gap: .4rem; min-height: 44px; padding: .5rem .4rem; font-size: .88rem }
.botoes .btn:disabled { cursor: not-allowed }
.aviso { margin: .4rem 0; font-size: .9rem; overflow-wrap: anywhere }
.uso { font-size: .95rem }
.barras { display: flex; gap: .5rem; margin-top: .4rem }
.barra { flex: 1; height: .5rem; border-radius: 99px; background: var(--linha); overflow: hidden }
.barra div { height: 100% }
.guia { margin: 1rem 0 0; padding: .75rem 1rem .75rem 2.2rem; border-radius: 10px; background: var(--b-base-bg); color: var(--b-base-fg) }
.guia li { padding: .25rem 0 }
.guia button { padding: .35rem 0; border: 0; background: none; color: inherit; font: inherit; font-weight: 600; text-decoration: underline; cursor: pointer }
.qr { display: block; width: min(280px, 100%); margin: 0 auto .75rem; border-radius: 8px }
@media (min-width: 768px) { .botoes { grid-template-columns: repeat(4, 1fr) } }
</style>
