// Estado da tela "Minha Loja" e as chamadas da API da vitrine (backend/core/vitrine_views.py).
import { reactive } from 'vue'
import { api } from '../api'

const PRODUTOS = '/vitrine/produtos/'

export function useVitrine() {
  const v = reactive({ config: null, produtos: [], servicos: [] })

  async function lerConfig() { v.config = await api('/vitrine/') }
  async function lerProdutos() {
    const todos = []
    let pagina = 1, r
    do {
      r = await api(`${PRODUTOS}?page_size=500&page=${pagina++}`)
      todos.push(...r.results)
    } while (r.next)
    v.produtos = todos
  }
  async function lerServicos() { v.servicos = await api('/vitrine/servicos/') }

  // Depois de gravar: se só a releitura falhar, a mudança valeu e não há erro a mostrar.
  const relerUso = () => lerConfig().catch(() => {})
  async function trocar(produto) {
    const i = v.produtos.findIndex((p) => p.id === produto.id)
    if (i >= 0) v.produtos[i] = produto
    else v.produtos.push(produto)
    await relerUso()
    return produto
  }

  return Object.assign(v, {
    carregar: () => Promise.all([lerConfig(), lerProdutos(), lerServicos()]),
    reordenar: () => lerProdutos().catch(() => {}),   // a ordem (destaque, categoria, nome) vem do servidor
    async salvarConfig(body) { v.config = await api('/vitrine/', { method: 'PATCH', body }) },
    async enviarCapa(arquivo, aoProgredir) {
      const form = new FormData()
      form.append('capa', arquivo)
      v.config = await api('/vitrine/capa/', { method: 'POST', form, aoProgredir })
    },
    async removerCapa() { v.config = await api('/vitrine/capa/', { method: 'DELETE' }) },
    async salvarProduto(id, body) {
      return trocar(await api(id ? `${PRODUTOS}${id}/` : PRODUTOS, { method: id ? 'PATCH' : 'POST', body }))
    },
    async excluirProduto(id) {
      await api(`${PRODUTOS}${id}/`, { method: 'DELETE' })
      v.produtos = v.produtos.filter((p) => p.id !== id)
      await relerUso()
    },
    async enviarFoto(id, arquivo, aoProgredir) {
      const form = new FormData()
      form.append('foto', arquivo)
      return trocar(await api(`${PRODUTOS}${id}/foto/`, { method: 'POST', form, aoProgredir }))
    },
    async removerFoto(id) { return trocar(await api(`${PRODUTOS}${id}/foto/`, { method: 'DELETE' })) },
    async marcarServicos(ids, valor) {
      v.servicos = await api('/vitrine/servicos/', { method: 'POST', body: { ids, valor } })
      await relerUso()
    },
  })
}
