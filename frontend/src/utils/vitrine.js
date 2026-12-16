// Textos e formatos da tela "Minha Loja".
import { brl } from '../api'

export const semAcento = (t) => String(t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim()

/** Preço da API (texto ou null) como aparece na vitrine. */
export const textoPreco = (preco) => (Number(preco) ? brl(preco) : 'Consulte')

/** Preço da API no formato do campo: "1234.56" vira "1.234,56". */
export const precoParaCampo = (preco) =>
  Number(preco) ? Number(preco).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : ''

/**
 * Lê o preço digitado ("30", "30,00", "1.234,56") e devolve o formato da API ("1234.56").
 * Vazio ou zero = null ("Consulte"). Texto inválido = undefined.
 */
export function lerPreco(texto) {
  let t = String(texto ?? '').replace(/R\$|\s/gi, '')
  if (!t) return null
  if (t.includes(',')) {
    if (!/^(\d+|\d{1,3}(\.\d{3})+),\d{0,2}$/.test(t)) return undefined
    t = t.replace(/\./g, '').replace(',', '.')
  } else if (/^\d{1,3}(\.\d{3})+$/.test(t)) {
    t = t.replace(/\./g, '')   // "1.234" são mil duzentos e trinta e quatro
  } else if (!/^\d+(\.\d{1,2})?$/.test(t)) {
    return undefined
  }
  const valor = Number(t)
  if (valor >= 1e8) return undefined   // limite do campo no servidor
  return valor ? valor.toFixed(2) : null
}

export const soDigitos = (t) => String(t || '').replace(/\D/g, '')

/** "5586999990000" vira "(86) 99999-0000"; o que não for um número completo volta como está. */
export function formatarWhatsapp(numero) {
  let d = soDigitos(numero)
  if (d.length > 11 && d.startsWith('55')) d = d.slice(2)
  const m = d.match(/^(\d{2})(\d{4,5})(\d{4})$/)
  return m ? `(${m[1]}) ${m[2]}-${m[3]}` : String(numero || '')
}

/** Copia um texto. Sem HTTPS (ex.: pelo IP da rede) não existe navigator.clipboard: usa o jeito antigo. */
export async function copiar(texto) {
  try {
    await navigator.clipboard.writeText(texto)
    return true
  } catch { /* tenta abaixo */ }
  const campo = document.createElement('textarea')
  campo.value = texto
  campo.readOnly = true
  campo.style.cssText = 'position:fixed;top:0;left:0;opacity:0'
  document.body.appendChild(campo)
  campo.select()
  let ok = false
  try { ok = document.execCommand('copy') } catch { /* sem suporte */ }
  campo.remove()
  return ok
}
