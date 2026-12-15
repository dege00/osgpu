<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, auth } from '../api'

const CARGO = { admin: 'Administrador', atendente: 'Atendente', tecnico: 'Técnico' }
const lista = ref([]), erro = ref(''), msg = ref(''), editando = ref(null), salvando = ref(false)
// Catálogo vem do backend (core/funcoes.py): grupos de caixinhas e modelos prontos.
const catalogo = ref({ grupos: [], modelos: {} })
const vazio = () => ({ first_name: '', username: '', email: '', telefone: '', cargo: 'atendente', senha: '', funcoes: [] })
const f = reactive(vazio())
const ehAdmin = computed(() => f.cargo === 'admin')
const totalFuncoes = computed(() => catalogo.value.grupos.reduce((n, g) => n + g.funcoes.length, 0))

const carregar = async () => {
  try { lista.value = (await api('/usuarios/?page_size=200')).results } catch (e) { erro.value = e.message }
}
onMounted(async () => {
  carregar()
  try {
    catalogo.value = await api('/funcoes/')
    if (!editando.value) aplicarModelo(f.cargo)
  } catch (e) { erro.value = e.message }
})

function aplicarModelo(nome) { f.funcoes = [...(catalogo.value.modelos[nome] || [])] }
function marcarTodas() { f.funcoes = catalogo.value.grupos.flatMap(g => g.funcoes.map(x => x.chave)) }
function limpar() { f.funcoes = [] }
function marcarGrupo(g, marcar) {
  const chaves = g.funcoes.map(x => x.chave)
  f.funcoes = marcar ? [...new Set([...f.funcoes, ...chaves])] : f.funcoes.filter(c => !chaves.includes(c))
}
const grupoCompleto = (g) => g.funcoes.every(x => f.funcoes.includes(x.chave))

// No cadastro novo, trocar o cargo já sugere as caixinhas do modelo (dá para ajustar depois).
watch(() => f.cargo, (cargo) => { if (!editando.value && cargo !== 'admin') aplicarModelo(cargo) })

function editar(u) {
  editando.value = u.id
  Object.assign(f, vazio(), {
    first_name: u.first_name || '', username: u.username, email: u.email || '',
    telefone: u.telefone || '', cargo: u.cargo, senha: '', funcoes: [...(u.funcoes || [])],
  })
  window.scrollTo(0, 0)
}
function cancelar() {
  editando.value = null
  Object.assign(f, vazio())
  aplicarModelo(f.cargo)
}

async function salvar() {
  erro.value = ''; msg.value = ''; salvando.value = true
  try {
    const body = { ...f, funcoes: ehAdmin.value ? [] : f.funcoes }
    if (editando.value && !body.senha) delete body.senha
    await api(editando.value ? `/usuarios/${editando.value}/` : '/usuarios/', {
      method: editando.value ? 'PATCH' : 'POST', body,
    })
    msg.value = editando.value ? 'Usuário atualizado.' : 'Usuário criado.'
    cancelar(); carregar()
  } catch (e) {
    erro.value = e.message   // limite_usuarios: a explicação vem do servidor
    if (e.code === 'limite_usuarios') window.scrollTo({ top: 0, behavior: 'smooth' })   // a mensagem fica no topo
  } finally { salvando.value = false }
}

async function alternar(u) {
  erro.value = ''; msg.value = ''
  try {
    await api(`/usuarios/${u.id}/`, { method: 'PATCH', body: { is_active: !u.is_active } })
    msg.value = u.is_active ? 'Usuário desativado.' : 'Usuário ativado.'
    carregar()
  } catch (e) { erro.value = e.message }
}

function resumoAcesso(u) {
  if (u.cargo === 'admin') return 'acesso total'
  const n = (u.funcoes || []).length
  if (!n) return 'nenhuma função'
  return n === totalFuncoes.value ? 'todas as funções' : `${n} ${n > 1 ? 'funções' : 'função'}`
}
</script>

<template>
  <h1>Usuários da assistência</h1>
  <div v-if="erro" class="erro" role="alert">{{ erro }}</div>
  <div v-if="msg" class="card" role="status">{{ msg }}</div>

  <form class="card" @submit.prevent="salvar">
    <h2>{{ editando ? 'Editar usuário' : 'Novo usuário' }}</h2>
    <div class="linha2">
      <label>Nome<input v-model="f.first_name" required /></label>
      <label>Usuário de acesso<input v-model="f.username" autocomplete="off" required /></label>
    </div>
    <div class="linha2">
      <label>Cargo
        <select v-model="f.cargo">
          <option v-for="(rotulo, valor) in CARGO" :key="valor" :value="valor">{{ rotulo }}</option>
        </select>
      </label>
      <label>WhatsApp<input v-model="f.telefone" inputmode="tel" /></label>
    </div>
    <div class="linha2">
      <label>E-mail<input v-model="f.email" type="email" /></label>
      <label>{{ editando ? 'Nova senha (deixe em branco para manter)' : 'Senha inicial' }}
        <input v-model="f.senha" type="password" minlength="8" :required="!editando" autocomplete="new-password" />
      </label>
    </div>

    <section class="funcoes">
      <h3>O que este usuário pode fazer</h3>
      <p v-if="ehAdmin" class="mudo">O administrador tem acesso a tudo, inclusive a esta tela de usuários.</p>
      <template v-else>
        <div class="atalhos">
          <span class="mudo">Preencher como:</span>
          <button type="button" class="chip" @click="aplicarModelo('tecnico')">Técnico</button>
          <button type="button" class="chip" @click="aplicarModelo('atendente')">Atendente</button>
          <button type="button" class="chip" @click="marcarTodas">Tudo</button>
          <button type="button" class="chip" @click="limpar">Nada</button>
        </div>
        <fieldset v-for="g in catalogo.grupos" :key="g.nome" class="grupo">
          <legend>
            <label class="caixa titulo-grupo">
              <input type="checkbox" :checked="grupoCompleto(g)" @change="marcarGrupo(g, $event.target.checked)" />
              {{ g.nome }}
            </label>
          </legend>
          <label v-for="x in g.funcoes" :key="x.chave" class="caixa">
            <input v-model="f.funcoes" type="checkbox" :value="x.chave" />
            <span>{{ x.rotulo }}</span>
          </label>
        </fieldset>
        <p v-if="!f.funcoes.length" class="mudo">Sem nenhuma caixinha marcada, o usuário só consulta OS, clientes, estoque e serviços.</p>
      </template>
    </section>

    <div class="acoes">
      <button class="btn" :disabled="salvando">{{ editando ? 'Salvar alterações' : 'Criar usuário' }}</button>
      <button v-if="editando" type="button" class="btn sec" @click="cancelar">Cancelar</button>
    </div>
  </form>

  <ul class="lista">
    <li v-for="u in lista" :key="u.id">
      <div>
        <strong>{{ u.first_name || u.username }}</strong>
        <span v-if="u.id === auth.user?.id" class="badge">você</span>
        <span v-if="u.bloqueado_por_senha" class="badge cancelado" title="Errou a senha muitas vezes. Toque em Ativar para liberar.">bloqueado (senha errada)</span>
        <span v-else-if="!u.is_active" class="badge cancelado">desativado</span><br />
        <span class="mudo">{{ u.username }} · {{ CARGO[u.cargo] }} · {{ resumoAcesso(u) }}{{ u.telefone ? ' · ' + u.telefone : '' }}</span>
      </div>
      <div class="acoes">
        <button class="chip" @click="editar(u)">Editar</button>
        <button v-if="u.id !== auth.user?.id" class="chip" @click="alternar(u)">{{ u.is_active ? 'Desativar' : 'Ativar' }}</button>
      </div>
    </li>
  </ul>
  <p v-if="!lista.length" class="vazio">Nenhum usuário cadastrado.</p>
</template>

<style scoped>
.funcoes { margin: .5rem 0 1rem }
.funcoes h3 { margin: .25rem 0 .5rem }
.atalhos { display: flex; flex-wrap: wrap; align-items: center; gap: .4rem; margin-bottom: .75rem }
.grupo { margin: 0 0 .6rem; padding: .4rem .75rem .6rem; border: 1px solid var(--linha); border-radius: 10px }
.grupo legend { padding: 0 .3rem }
.caixa { display: flex; align-items: flex-start; gap: .5rem; margin: .35rem 0; font-weight: normal; cursor: pointer }
.caixa input { width: auto; margin-top: .2rem; flex: none }
.titulo-grupo { font-weight: 600; margin: 0 }
</style>
