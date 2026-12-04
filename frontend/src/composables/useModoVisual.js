// Modo visual claro/escuro/sistema. O PrimeVue 5 usa light-dark() e a classe .app-dark
// no <html> para trocar a paleta; aqui só cuidamos da preferência e do theme-color.
import { readonly, ref } from 'vue'

const CHAVE = 'modo_visual'
const MODOS = ['claro', 'escuro', 'sistema']
const COR_CLARO = '#F4F5F7'
const COR_ESCURO = '#0E1311'

export const modo = ref('sistema')
export const escuro = ref(false)

let consulta = null

function prefereEscuro() {
  try { return consulta?.matches ?? false } catch { return false }
}

function aplicar() {
  const dark = modo.value === 'escuro' || (modo.value === 'sistema' && prefereEscuro())
  escuro.value = dark
  const raiz = document.documentElement
  raiz.classList.toggle('app-dark', dark)
  raiz.style.colorScheme = dark ? 'dark' : 'light'
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? COR_ESCURO : COR_CLARO)
}

/** Aplica o modo salvo antes da montagem, para não piscar o tema errado. */
export function iniciarModoVisual() {
  try {
    const salvo = localStorage.getItem(CHAVE)
    if (MODOS.includes(salvo)) modo.value = salvo
  } catch { /* preferência é só conveniência */ }
  consulta = window.matchMedia?.('(prefers-color-scheme: dark)') || null
  consulta?.addEventListener?.('change', () => { if (modo.value === 'sistema') aplicar() })
  aplicar()
}

export function definirModo(valor) {
  modo.value = MODOS.includes(valor) ? valor : 'sistema'
  try { localStorage.setItem(CHAVE, modo.value) } catch { /* preferência é só conveniência */ }
  aplicar()
}

export function alternarModo() {
  definirModo(escuro.value ? 'claro' : 'escuro')
}

export const modoEscuro = readonly(escuro)
