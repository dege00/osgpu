<script setup>
import { reactive, ref } from 'vue'
import { formatarWhatsapp, soDigitos } from '../../utils/vitrine'
import AparenciaVitrine from './AparenciaVitrine.vue'

const props = defineProps({ v: { type: Object, required: true }, planoMaior: Boolean })
const f = reactive({ whatsapp: '', saudacao: '', sobre: '' })
const erro = ref(''), salvo = ref(false), salvando = ref(false)
let whatsappInicial = ''

function preencher() {
  const c = props.v.config
  whatsappInicial = formatarWhatsapp(c.whatsapp_efetivo || c.whatsapp)
  Object.assign(f, { whatsapp: whatsappInicial, saudacao: c.saudacao, sobre: c.sobre })
}
preencher()

async function salvar() {
  erro.value = ''; salvo.value = false; salvando.value = true
  const body = { saudacao: f.saudacao, sobre: f.sobre }
  // Só envia se mudou: sem número próprio, a vitrine continua acompanhando o telefone da loja.
  if (soDigitos(f.whatsapp) !== soDigitos(whatsappInicial)) body.whatsapp = f.whatsapp
  try { await props.v.salvarConfig(body); preencher(); salvo.value = true }
  catch (e) { erro.value = e.message } finally { salvando.value = false }
}
</script>

<template>
  <div>
    <form class="card" @submit.prevent="salvar" @input="salvo = false">
      <p class="endereco">
        <strong>Endereço da vitrine</strong><br />
        <template v-if="v.config.link">{{ v.config.link }}</template>
        <span v-else class="mudo">Sua loja ainda não tem um endereço próprio. Fale com o suporte para criar o seu.</span>
      </p>
      <label>WhatsApp
        <input v-model="f.whatsapp" type="tel" autocomplete="off" maxlength="20" placeholder="(86) 99999-9999" aria-describedby="dica-whatsapp"
          @blur="f.whatsapp = formatarWhatsapp(f.whatsapp)" />
      </label>
      <p id="dica-whatsapp" class="mudo dica">É para esse número que os clientes vão mandar mensagem. Vazio: usa o telefone da loja.</p>
      <label>Saudação (opcional)
        <input v-model="f.saudacao" maxlength="150" placeholder="Ex.: Olá! Vi no catálogo e gostei:" />
        <span class="mudo contador">{{ f.saudacao.length }}/150</span>
      </label>
      <label>Sobre a loja (opcional)
        <textarea v-model="f.sobre" maxlength="300" placeholder="Ex.: Rua Exemplo, 100, Centro. Seg. a sáb., das 8h às 18h."></textarea>
        <span class="mudo contador">{{ f.sobre.length }}/300</span>
      </label>
      <div v-if="erro" class="erro" role="alert">{{ erro }}</div>
      <div class="acoes">
        <button class="btn" :disabled="salvando">{{ salvando ? 'Salvando…' : 'Salvar' }}</button>
        <span class="salvo" role="status">{{ salvo ? 'Salvo' : '' }}</span>
      </div>
    </form>
    <AparenciaVitrine :v="v" />
  </div>
</template>

<style scoped>
.endereco { margin: 0 0 1rem; font-size: .95rem; overflow-wrap: anywhere }
.dica { margin: -.4rem 0 .9rem }
.contador { display: block; text-align: right; font-weight: 400 }
.acoes { align-items: center }
.acoes .btn { min-height: 44px }
.salvo { color: var(--acento-texto); font-weight: 600 }
</style>
