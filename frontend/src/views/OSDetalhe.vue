<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Assinatura from '../components/Assinatura.vue'
import { api, brl, dataBR, dataHoraBR, pode, STATUS, temRecurso } from '../api'
import { comprimirImagem } from '../utils/imagem'
import { urlMidia } from '../utils/midia'
const route = useRoute(), router = useRouter()
const os = ref(null), pecas = ref([]), servicos = ref([]), erro = ref(''), msg = ref('')
const inputCamera = ref(null), inputGaleria = ref(null)
const enviandoFoto = ref(false), fotoAtual = ref(0), fotoTotal = ref(0), fotoSalvando = ref(null)
const LIMITE_FOTO_ORIGINAL = 20 * 1024 * 1024
// tipo 'avulsa' só existe na tela: vai ao servidor como tipo "peca" sem o campo peca (sem vínculo com o estoque).
const item = reactive({ tipo: 'servico', peca: '', servico: '', descricao: '', quantidade: 1, valor_unitario: '', custo_unitario: '' })
const servicoAvulso = computed(() => item.tipo === 'servico' && item.servico === 'outro')
const forma = ref('pix'), valorPagamento = ref('')
const itemEdit = reactive({ id: null, quantidade: 1, valor_unitario: '' })
const restante = computed(() => os.value ? Number(os.value.total) - Number(os.value.pago) : 0)
const checklistItens = computed(() => Array.isArray(os.value?.checklist_itens) ? os.value.checklist_itens : [])
const wrap = (fn) => async (...a) => { erro.value = ''; msg.value = ''; try { await fn(...a) } catch (e) { erro.value = e.message } }

const carregar = wrap(async () => { os.value = await api(`/os/${route.params.id}/`) })
async function recarregarFotos() {
  if (!os.value) return
  try {
    const atual = await api(`/os/${route.params.id}/`)
    os.value.fotos = atual.fotos
  } catch { /* mantém a tela atual se a atualização falhar */ }
}
function aoVoltar() {
  if (document.visibilityState === 'visible' && os.value) recarregarFotos()
}
onMounted(async () => {
  document.addEventListener('visibilitychange', aoVoltar)
  window.addEventListener('pageshow', aoVoltar)
  await carregar()
  // Cada lista carrega por conta própria: uma falha não derruba a outra nem a tela.
  // Peças do estoque só com o recurso "estoque" no plano.
  const listas = [api('/servicos/?ativo=true&page_size=200').then((r) => { servicos.value = r.results })]
  if (temRecurso('estoque')) listas.push(api('/pecas/?page_size=200').then((r) => { pecas.value = r.results }))
  const falhas = (await Promise.allSettled(listas)).filter((r) => r.status === 'rejected')
  if (falhas.length && !erro.value) erro.value = falhas[0].reason?.message || 'Erro ao carregar as listas.'
})
onUnmounted(() => {
  document.removeEventListener('visibilitychange', aoVoltar)
  window.removeEventListener('pageshow', aoVoltar)
})

const mudarStatus = wrap(async (s) => { os.value = await api(`/os/${os.value.id}/status/`, { method: 'POST', body: { status: s } }) })
const salvarLaudo = wrap(async () => { await api(`/os/${os.value.id}/`, { method: 'PATCH', body: { laudo: os.value.laudo, desconto: os.value.desconto } }); await carregar(); msg.value = 'Salvo.' })
const addItem = wrap(async () => {
  const body = { os: os.value.id, tipo: item.tipo, quantidade: item.quantidade }
  if (item.tipo === 'peca') body.peca = item.peca
  else if (item.tipo === 'avulsa') {
    Object.assign(body, { tipo: 'peca', descricao: item.descricao, valor_unitario: item.valor_unitario })
    if (pode('custos.ver') && item.custo_unitario !== '') body.custo_unitario = item.custo_unitario
  } else if (servicoAvulso.value) { body.descricao = item.descricao; body.valor_unitario = item.valor_unitario || 0 }
  else if (item.servico) body.servico = item.servico
  else { erro.value = 'Escolha um serviço.'; return }
  await api('/itens/', { method: 'POST', body })
  Object.assign(item, { peca: '', servico: '', descricao: '', quantidade: 1, valor_unitario: '', custo_unitario: '' })
  await carregar()
})
const delItem = wrap(async (id) => { await api(`/itens/${id}/`, { method: 'DELETE' }); await carregar() })
function editarItem(i) { itemEdit.id = i.id; itemEdit.quantidade = i.quantidade; itemEdit.valor_unitario = i.valor_unitario }
function cancelarItem() { itemEdit.id = null }
const salvarItem = wrap(async () => {
  await api(`/itens/${itemEdit.id}/`, { method: 'PATCH', body: { quantidade: itemEdit.quantidade, valor_unitario: itemEdit.valor_unitario } })
  cancelarItem(); await carregar()
})
const assinar = wrap(async (data) => { os.value = await api(`/os/${os.value.id}/assinar/`, { method: 'POST', body: { assinatura: data } }) })
function abrirCamera() { inputCamera.value?.click() }
function abrirGaleria() { inputGaleria.value?.click() }
async function subirFotos(e) {
  const arquivos = Array.from(e.target.files || [])
  e.target.value = ''
  if (!arquivos.length) return
  erro.value = ''; msg.value = ''
  enviandoFoto.value = true
  fotoTotal.value = arquivos.length
  const falhas = []
  let enviadas = 0
  try {
    for (let i = 0; i < arquivos.length; i++) {
      fotoAtual.value = i + 1
      let foto
      try {
        foto = await comprimirImagem(arquivos[i])
      } catch (err) {
        if (arquivos[i].size > LIMITE_FOTO_ORIGINAL) {
          const mb = (arquivos[i].size / (1024 * 1024)).toFixed(1)
          falhas.push(`Foto ${i + 1}: ${err.message} Ela tem ${mb} MB; o limite é 20 MB.`)
          continue
        }
        foto = arquivos[i]
      }
      try {
        const form = new FormData()
        form.append('os', os.value.id)
        form.append('imagem', foto)
        await api('/fotos/', { method: 'POST', form })
        enviadas++
      } catch (err) {
        falhas.push(`Foto ${i + 1}: ${err.message}`)
      }
    }
    if (enviadas) await carregar()
    if (falhas.length) erro.value = falhas.join(' · ')
    else msg.value = `${enviadas} foto${enviadas > 1 ? 's' : ''} enviada${enviadas > 1 ? 's' : ''}.`
  } finally {
    enviandoFoto.value = false
    fotoAtual.value = 0
    fotoTotal.value = 0
  }
}
const delFoto = wrap(async (id) => { await api(`/fotos/${id}/`, { method: 'DELETE' }); await carregar() })
async function atualizarFoto(f, dados) {
  erro.value = ''; msg.value = ''
  fotoSalvando.value = f.id
  try {
    const atual = await api(`/fotos/${f.id}/`, { method: 'PATCH', body: dados })
    Object.assign(f, atual)
    if (dados.visivel_cliente === true) msg.value = 'Foto visível no link do cliente.'
    else if (dados.visivel_cliente === false) msg.value = 'Foto ocultada do link do cliente.'
    else if ('tipo' in dados) msg.value = 'Tipo da foto atualizado.'
    else if ('legenda' in dados) msg.value = 'Legenda salva.'
  } catch (e) {
    erro.value = e.message
    await carregar()
  } finally {
    fotoSalvando.value = null
  }
}
const whatsapp = wrap(async () => { const r = await api(`/os/${os.value.id}/whatsapp/`); window.open(r.url, '_blank') })
const pdf = wrap(async () => { const b = await api(`/os/${os.value.id}/pdf/`, { blob: true }); window.open(URL.createObjectURL(b), '_blank') })
const pagar = wrap(async () => {
  const body = { forma: forma.value }
  if (valorPagamento.value !== '' && valorPagamento.value !== null) body.valor = valorPagamento.value
  os.value = await api(`/os/${os.value.id}/pagar/`, { method: 'POST', body })
  valorPagamento.value = ''; msg.value = 'Pagamento registrado no caixa.'
})
const excluir = wrap(async () => { if (confirm('Excluir esta OS? As peças voltam ao estoque.')) { await api(`/os/${os.value.id}/`, { method: 'DELETE' }); router.push('/os') } })
const podeEditar = computed(() => pode('os.editar'))
const linkPublico = computed(() => os.value ? `${location.origin}/r/${os.value.token}` : '')
</script>
<template>
  <div v-if="os">
    <div class="topo">
      <div><h1>OS #{{ os.numero }}</h1><span class="badge" :class="os.status">{{ os.status_label }}</span></div>
      <div class="acoes"><button class="btn wpp" @click="whatsapp">Enviar no WhatsApp</button><template v-if="temRecurso('pdf')"><button class="btn sec" @click="pdf">PDF</button><RouterLink class="btn sec" :to="`/os/${os.id}/imprimir`">Imprimir</RouterLink></template></div>
    </div>
    <div v-if="erro" class="erro" role="alert">{{ erro }}</div><div v-if="msg" class="card" role="status">{{ msg }}</div>

    <div class="card">
      <h2>Andamento</h2>
      <div class="filtros"><button v-for="(l, k) in STATUS" :key="k" class="chip" :class="{ on: os.status === k }" :disabled="!podeEditar" @click="mudarStatus(k)">{{ l }}</button></div>
      <p class="mudo">Link do cliente: <a :href="linkPublico" target="_blank">{{ linkPublico }}</a></p>
    </div>

    <div class="card">
      <h2>{{ os.cliente_nome }}</h2>
      <p>{{ os.tipo_aparelho }} {{ os.marca }} {{ os.modelo }}<template v-if="os.numero_serie"> <span class="mudo">· Nº de série {{ os.numero_serie }}</span></template><template v-if="os.imei"> <span class="mudo">· IMEI {{ os.imei }}</span></template><br />
        <strong>Defeito:</strong> {{ os.defeito }}<br />
        <span class="mudo">Entrada {{ dataHoraBR(os.criado_em) }} · Previsão {{ dataBR(os.previsao_entrega) }}<template v-if="os.senha_aparelho"> · Senha: {{ os.senha_aparelho }}</template></span></p>
      <div v-if="checklistItens.length || os.checklist || os.observacao_entrada" class="checklist-respostas">
        <p v-for="(i, idx) in checklistItens" :key="idx"><strong>{{ i.nome }}:</strong> {{ i.resposta === 'sim' ? 'Sim' : 'Não' }}</p>
        <template v-if="os.checklist"><p class="mudo">Checklist anterior:</p><div class="checklist-texto">{{ os.checklist }}</div></template>
        <p v-if="os.observacao_entrada"><strong>Observações:</strong> {{ os.observacao_entrada }}</p>
      </div>
    </div>

    <div class="card">
      <h2>Peças e serviços</h2>
      <table v-if="os.itens.length">
        <thead><tr><th>Item</th><th class="r">Qtd</th><th class="r">Subtotal</th><th></th></tr></thead>
        <tbody>
          <tr v-for="i in os.itens" :key="i.id">
            <template v-if="itemEdit.id === i.id">
              <td>{{ i.descricao }}</td>
              <td colspan="2">
                <div class="acoes" style="align-items:center">
                  <label style="margin:0">Qtd<input v-model.number="itemEdit.quantidade" type="number" min="1" style="width:5rem" /></label>
                  <label style="margin:0">Valor unit. (R$)<input v-model="itemEdit.valor_unitario" type="number" step="0.01" min="0" style="width:7rem" /></label>
                </div>
              </td>
              <td class="r"><button class="chip" @click="salvarItem">Salvar</button> <button class="chip" @click="cancelarItem">Cancelar</button></td>
            </template>
            <template v-else>
              <td>{{ i.descricao }}</td>
              <td class="r">{{ i.quantidade }}</td>
              <td class="r">{{ brl(i.subtotal) }}</td>
              <td class="r"><template v-if="podeEditar"><button class="chip" @click="editarItem(i)">Editar</button> <button class="chip" @click="delItem(i.id)" :aria-label="`Remover ${i.descricao}`">Remover</button></template></td>
            </template>
          </tr>
        </tbody>
      </table>
      <form v-if="podeEditar" @submit.prevent="addItem" style="margin-top:1rem">
        <div class="linha2">
          <label>Tipo<select v-model="item.tipo"><option value="servico">Serviço</option><option v-if="temRecurso('estoque')" value="peca">Peça do estoque</option><option value="avulsa">Peça avulsa</option></select></label>
          <label v-if="item.tipo === 'peca'">Peça<select v-model="item.peca" required><option value="" disabled>Escolha…</option><option v-for="p in pecas" :key="p.id" :value="p.id">{{ p.nome }} ({{ p.quantidade }} un · {{ brl(p.preco) }})</option></select></label>
          <label v-else-if="item.tipo === 'servico'">Serviço<select v-model="item.servico" required><option value="" disabled>Escolha…</option><option v-for="s in servicos" :key="s.id" :value="s.id">{{ s.nome }} ({{ brl(s.preco) }})</option><option value="outro">Outro serviço (digitar)</option></select></label>
        </div>
        <div class="linha2">
          <label v-if="item.tipo === 'peca' || item.tipo === 'avulsa' || servicoAvulso">Descrição<input v-model="item.descricao" required /></label>
          <label>Quantidade<input v-model.number="item.quantidade" type="number" min="1" /></label>
        </div>
        <div v-if="servicoAvulso" class="linha2">
          <label>Valor unitário<input v-model="item.valor_unitario" type="number" step="0.01" min="0" /></label>
        </div>
        <div v-if="item.tipo === 'avulsa'" class="linha2">
          <label>Valor unitário<input v-model="item.valor_unitario" type="number" step="0.01" min="0.01" required /></label>
          <label v-if="pode('custos.ver')">Custo unitário (opcional)<input v-model="item.custo_unitario" type="number" step="0.01" min="0" /></label>
        </div>
        <button class="btn sec">Adicionar item</button>
      </form>
      <hr style="border:0;border-top:1px solid var(--linha);margin:1rem 0" />
      <div class="linha2">
        <label>Desconto (R$)<input v-model="os.desconto" type="number" step="0.01" min="0" :disabled="!podeEditar" /></label>
        <div><span class="mudo">Total</span><h1>{{ brl(os.total) }}</h1>
          <span v-if="os.custo !== undefined" class="mudo">Custo {{ brl(os.custo) }} · Lucro {{ brl(os.lucro) }}</span></div>
      </div>
      <label>Laudo técnico<textarea v-model="os.laudo" :disabled="!podeEditar"></textarea></label>
      <button v-if="podeEditar" class="btn" @click="salvarLaudo">Salvar laudo e desconto</button>
    </div>

    <div class="card">
      <h2>Fotos do aparelho</h2>
      <p class="mudo">Fotos marcadas como “Mostrar ao cliente” aparecem no link público da OS. Por isso, não mostre senhas, documentos ou dados pessoais na imagem.</p>
      <div class="fotos">
        <div v-for="f in os.fotos" :key="f.id" class="foto-item">
          <div class="foto-topo">
            <img :src="urlMidia(f.imagem)" alt="Foto do aparelho" />
            <svg v-if="f.visivel_cliente" class="icone-visivel" viewBox="0 0 24 24" width="17" height="17" role="img" aria-label="Visível no link do cliente">
              <title>Visível no link do cliente</title>
              <path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z" fill="none" stroke="currentColor" stroke-width="2" />
              <circle cx="12" cy="12" r="3" fill="currentColor" />
            </svg>
          </div>
          <label class="mostrar-cliente"><input type="checkbox" :checked="f.visivel_cliente" :disabled="!podeEditar || fotoSalvando === f.id" @change="atualizarFoto(f, { visivel_cliente: $event.target.checked })" /> Mostrar ao cliente</label>
          <label>Tipo
            <select v-model="f.tipo" :disabled="!podeEditar || fotoSalvando === f.id" @change="atualizarFoto(f, { tipo: f.tipo })">
              <option value="entrada">Entrada</option>
              <option value="servico">Serviço</option>
            </select>
          </label>
          <label class="campo-legenda">Legenda
            <input v-model="f.legenda" maxlength="120" placeholder="Opcional" :disabled="!podeEditar || fotoSalvando === f.id" @blur="atualizarFoto(f, { legenda: f.legenda })" />
          </label>
          <button v-if="podeEditar" class="chip" :disabled="fotoSalvando === f.id" @click="delFoto(f.id)">Remover</button>
        </div>
      </div>
      <div v-if="podeEditar" class="acoes" style="margin-top:.75rem">
        <button type="button" class="btn sec" :disabled="enviandoFoto" @click="abrirCamera">Tirar foto</button>
        <button type="button" class="btn sec" :disabled="enviandoFoto" @click="abrirGaleria">Escolher da galeria</button>
        <span class="mudo dica-camera">Se o celular fechar o navegador ao abrir a câmera, feche outros apps e abas ou diminua a resolução da câmera.</span>
      </div>
      <input ref="inputCamera" type="file" accept="image/*" capture="environment" style="display:none" @change="subirFotos" />
      <input ref="inputGaleria" type="file" accept="image/*" multiple style="display:none" @change="subirFotos" />
      <p v-if="enviandoFoto" class="mudo" role="status">Enviando foto {{ fotoAtual }} de {{ fotoTotal }}…</p>
      <p v-else-if="podeEditar" class="mudo">As fotos são reduzidas no celular antes do envio. Na galeria você pode escolher várias.</p>
    </div>

    <div v-if="temRecurso('assinatura')" class="card">
      <h2>Assinatura do cliente</h2>
      <img v-if="os.assinatura" :src="urlMidia(os.assinatura)" alt="Assinatura" style="max-width:300px;border:1px solid var(--linha);border-radius:8px;background:#fff" />
      <template v-if="podeEditar">
        <p class="mudo" v-if="!os.assinatura">Peça para o cliente assinar com o dedo confirmando o estado do aparelho.</p>
        <Assinatura @salvar="assinar" />
      </template>
      <p v-else-if="!os.assinatura" class="mudo">Sem assinatura.</p>
    </div>

    <div class="card" v-if="pode('os.receber') && restante > 0 && os.status !== 'cancelado'">
      <h2>Receber pagamento</h2>
      <p>Restante: <strong>{{ brl(restante) }}</strong></p>
      <div class="linha2">
        <label>Forma<select v-model="forma"><option value="pix">Pix</option><option value="dinheiro">Dinheiro</option><option value="debito">Débito</option><option value="credito">Crédito</option></select></label>
        <label>Valor a receber (R$)<input v-model="valorPagamento" type="number" step="0.01" min="0.01" :placeholder="String(restante)" /></label>
      </div>
      <p class="mudo">Deixe o valor em branco para receber o restante.</p>
      <button class="btn" @click="pagar">Registrar pagamento</button>
    </div>

    <button v-if="pode('os.excluir')" class="btn perigo" @click="excluir">Excluir OS</button>
  </div>
</template>
<style scoped>
.foto-item { width: 11rem; padding: .5rem; border: 1px solid var(--linha); border-radius: 10px; background: var(--card) }
.foto-topo { position: relative }
.foto-item img { width: 100%; height: 8rem; object-fit: cover; border-radius: 8px; border: 1px solid var(--linha) }
.foto-item label { display: block; margin-top: .4rem; font-size: .8rem }
.foto-item .mostrar-cliente { display: flex; align-items: center; gap: .35rem; margin-top: .5rem }
.foto-item .campo-legenda input { width: 100% }
.foto-item .chip { margin-top: .5rem }
.icone-visivel { position: absolute; top: .3rem; right: .3rem; padding: 3px; border-radius: 50%; background: rgba(255, 255, 255, .92); color: #14543B }
.dica-camera { flex-basis: 100%; font-size: .75rem }
.checklist-texto { white-space: pre-line; padding: .6rem .75rem; border: 1px solid var(--linha); border-radius: 8px; background: var(--card) }
</style>
