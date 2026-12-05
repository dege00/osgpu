// Modo visual: claro, escuro ou sistema (padrão). A escolha fica no navegador (localStorage).
import { ref } from 'vue'

const CHAVE = 'modo_visual'
const MODOS = ['sistema', 'claro', 'escuro']
const consulta = typeof matchMedia === 'function' ? matchMedia('(prefers-color-scheme: dark)') : null

function lerModo() {
  try { const m = localStorage.getItem(CHAVE); return MODOS.includes(m) ? m : 'sistema' } catch { return 'sistema' }
}

export const modo = ref(lerModo())

function aplicar() {
  const escuro = modo.value === 'escuro' || (modo.value === 'sistema' && !!consulta?.matches)
  document.documentElement.classList.toggle('dark', escuro)
}

export function definirModo(novo) {
  if (!MODOS.includes(novo)) return
  modo.value = novo
  try { localStorage.setItem(CHAVE, novo) } catch { /* preferência é só conveniência */ }
  aplicar()
}

/** Alterna na ordem: sistema, claro, escuro. */
export const alternarModo = () => definirModo(MODOS[(MODOS.indexOf(modo.value) + 1) % MODOS.length])

export function iniciarModoVisual() {
  aplicar()
  consulta?.addEventListener?.('change', () => { if (modo.value === 'sistema') aplicar() })
}
