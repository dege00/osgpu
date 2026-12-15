<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { api, auth, pode, setSession, temRecurso } from '../api'
import { urlMidia } from '../utils/midia'
import MinhaSenha from '../components/MinhaSenha.vue'

const f = reactive({ nome: '', telefone: '', documento: '', endereco: '', termo_garantia: '' })
const erro = ref(''), msg = ref(''), salvando = ref(false)
// Plano básico (Ajustes sem administração): o administrador altera só o nome (uma vez) e o termo de garantia.
const edicaoLimitada = computed(() => !pode('loja.configurar') && temRecurso('ajustes') && auth.user?.cargo === 'admin')
const nomeAlterado = computed(() => !!auth.user?.loja?.nome_alterado)
const logoAtual = ref(''), arquivoLogo = ref(null)


const exportando = ref(''), exportarErro = ref('')

// Cartão do plano: só para loja fora do completo e sem limite de OS (com limite, o contador fica na tela Início).
const plano = computed(() => {
  const loja = auth.user?.loja
  if (!loja?.plano || !loja.uso_os) return null
  const { usadas, limite } = loja.uso_os
  if (loja.plano === 'completo' || limite != null) return null
  return { rotulo: loja.plano_rotulo || loja.plano, usadas }
})

async function carregar() {
  try {
    const u = await api('/auth/eu/')
    setSession({ usuario: u })
    Object.assign(f, {
      nome: u.loja?.nome || '', telefone: u.loja?.telefone || '', documento: u.loja?.documento || '',
      endereco: u.loja?.endereco || '', termo_garantia: u.loja?.termo_garantia || '',
    })
    logoAtual.value = u.loja?.logo || ''
  } catch (e) { erro.value = e.message }
}
onMounted(carregar)

let urlLogo = ''
function escolherLogo(e) {
  const file = e.target.files[0]
  arquivoLogo.value = file || null
  if (urlLogo) URL.revokeObjectURL(urlLogo)
  urlLogo = file ? URL.createObjectURL(file) : ''
  if (urlLogo) logoAtual.value = urlLogo
}

async function salvar() {
  erro.value = ''; msg.value = ''; salvando.value = true
  try {
    const form = new FormData()
    for (const [k, v] of Object.entries(f)) form.append(k, v ?? '')
    if (arquivoLogo.value) form.append('logo', arquivoLogo.value)
    const u = await api('/auth/eu/', { method: 'PATCH', form })
    setSession({ usuario: u })
    logoAtual.value = u.loja?.logo || logoAtual.value
    if (urlLogo) URL.revokeObjectURL(urlLogo)
    urlLogo = ''
    arquivoLogo.value = null
    msg.value = 'Dados da assistência salvos.'
  } catch (e) { erro.value = e.message } finally { salvando.value = false }
}

async function salvarLimitado() {
  erro.value = ''; msg.value = ''
  const body = { termo_garantia: f.termo_garantia }
  const novoNome = f.nome.trim()
  if (!nomeAlterado.value && novoNome && novoNome !== auth.user?.loja?.nome) {
    if (!window.confirm(`No seu plano, o nome da loja só pode ser alterado uma vez. Mudar para "${novoNome}"?`)) return
    body.nome = novoNome
  }
  salvando.value = true
  try {
    const u = await api('/auth/eu/', { method: 'PATCH', body })
    setSession({ usuario: u })
    f.nome = u.loja?.nome || f.nome
    msg.value = 'Dados da assistência salvos.'
  } catch (e) { erro.value = e.message } finally { salvando.value = false }
}

async function exportar(tipo) {
  exportarErro.value = ''; exportando.value = tipo
  try {
    const blob = await api(`/exportar/${tipo}/`, { blob: true })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${tipo}-${new Date().toISOString().slice(0, 10)}.xlsx`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  } catch (e) { exportarErro.value = e.message } finally { exportando.value = '' }
}
</script>

<template>
  <h1>Configurações da assistência</h1>
  <div v-if="erro" class="erro" role="alert">{{ erro }}</div>
  <div v-if="msg" class="card" role="status">{{ msg }}</div>

  <section v-if="plano" class="card">
    <h2>Plano {{ plano.rotulo }} · {{ plano.usadas }} OS este mês</h2>
  </section>

  <form v-if="pode('loja.configurar')" class="card" @submit.prevent="salvar">
    <h2>Dados que aparecem na OS e no PDF</h2>
    <label>Nome da assistência<input v-model="f.nome" required /></label>
    <div class="linha2">
      <label>WhatsApp / telefone<input v-model="f.telefone" inputmode="tel" /></label>
      <label>CNPJ / CPF<input v-model="f.documento" /></label>
    </div>
    <label>Endereço<input v-model="f.endereco" /></label>
    <label>Termo de garantia<textarea v-model="f.termo_garantia" placeholder="Escreva o termo de garantia que vai na OS e no PDF."></textarea></label>

    <label>Logotipo (usado no PDF)
      <input type="file" accept="image/*" @change="escolherLogo" />
    </label>
    <p v-if="logoAtual" class="mudo"><img :src="urlMidia(logoAtual)" alt="Logotipo atual" style="max-width:160px;max-height:80px;border:1px solid var(--linha);border-radius:8px;background:#fff;padding:.25rem" /></p>

    <button class="btn" :disabled="salvando">{{ salvando ? 'Salvando…' : 'Salvar configurações' }}</button>
  </form>

  <form v-else-if="edicaoLimitada" class="card" @submit.prevent="salvarLimitado">
    <h2>Dados que aparecem na OS e no PDF</h2>
    <label>Nome da assistência<input v-model="f.nome" required :disabled="nomeAlterado" /></label>
    <p class="mudo">{{ nomeAlterado ? 'O nome da loja já foi alterado uma vez.' : 'No seu plano, o nome da loja pode ser alterado uma única vez.' }}</p>
    <label>Termo de garantia<textarea v-model="f.termo_garantia" placeholder="Escreva o termo de garantia que vai na OS e no PDF."></textarea></label>
    <button class="btn" :disabled="salvando">{{ salvando ? 'Salvando…' : 'Salvar' }}</button>
  </form>

  <MinhaSenha />

  <section v-if="pode('dados.exportar')" class="card">
    <h2>Exportar dados</h2>
    <p class="mudo">Baixe uma planilha Excel (.xlsx) com os dados da sua assistência.</p>
    <div v-if="exportarErro" class="erro" role="alert">{{ exportarErro }}</div>
    <div class="linha2">
      <button class="btn" type="button" :disabled="!!exportando" @click="exportar('clientes')">
        {{ exportando === 'clientes' ? 'Gerando…' : 'Baixar clientes (.xlsx)' }}
      </button>
      <button class="btn" type="button" :disabled="!!exportando" @click="exportar('pecas')">
        {{ exportando === 'pecas' ? 'Gerando…' : 'Baixar produtos (.xlsx)' }}
      </button>
    </div>
  </section>
</template>
