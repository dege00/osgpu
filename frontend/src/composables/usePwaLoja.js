// App instalável (PWA) por loja: troca o manifest, o ícone do iPhone
// (apple-touch-icon) e o título pelo que é da loja. Sem loja com apelido
// (login, lojas antigas ou logout), volta ao manifest e aos ícones do OSGPU.

const MANIFEST_PADRAO = '/manifest.webmanifest'
const APPLE_PADRAO = '/apple-touch-icon.png'

let hrefManifestPadrao = MANIFEST_PADRAO
let tituloPadrao = 'OSGPU'
let seq = 0 // invalida buscas antigas quando a loja muda rápido
let linkManifest = null
let linkApple = null
let metaApple = null

function acharLinks() {
  linkManifest = document.querySelector('link[rel="manifest"]')
  if (!linkManifest) {
    linkManifest = document.createElement('link')
    linkManifest.rel = 'manifest'
    document.head.appendChild(linkManifest)
  }
  linkApple = document.querySelector('link[rel="apple-touch-icon"]')
  if (!linkApple) {
    linkApple = document.createElement('link')
    linkApple.rel = 'apple-touch-icon'
    document.head.appendChild(linkApple)
  }
  metaApple = document.querySelector('meta[name="apple-mobile-web-app-title"]')
}

/** Guarda o manifest/título padrão (chamar uma vez, depois do app carregar). */
export function iniciarPwaLoja() {
  acharLinks()
  hrefManifestPadrao = linkManifest.getAttribute('href') || MANIFEST_PADRAO
  tituloPadrao = document.title || 'OSGPU'
}

function definirTituloApple(nome) {
  if (!metaApple) {
    metaApple = document.createElement('meta')
    metaApple.setAttribute('name', 'apple-mobile-web-app-title')
    document.head.appendChild(metaApple)
  }
  metaApple.setAttribute('content', nome)
}

function urlManifest(slug) {
  return `/api/publico/loja/${encodeURIComponent(slug)}/manifest.webmanifest`
}

// O endpoint não expõe o id da loja; o caminho do ícone gerado (/media/pwa/<id>/...)
// já traz o id, então o apple-touch fica na mesma pasta.
function iconeApple(dados) {
  const lista = Array.isArray(dados?.icons) ? dados.icons : []
  const gerado = lista.find((i) => typeof i?.src === 'string' && i.src.startsWith('/media/pwa/'))
  return gerado ? gerado.src.replace(/[^/]+$/, 'apple-touch-icon.png') : APPLE_PADRAO
}

// Accept */*: pedir só application/manifest+json dava 406 no backend antigo.
async function buscarManifest(href) {
  const r = await fetch(href, { cache: 'no-store', headers: { Accept: '*/*' } })
  if (!r.ok) throw new Error('manifest')
  return r.json()
}

/** Aplica a identidade do app da loja (manifest, ícone do iPhone e título). */
export async function aplicarPwaLoja(loja) {
  const slug = String(loja?.slug || '').trim()
  if (!slug) { restaurarPwa(); return }

  acharLinks()
  const atual = ++seq
  const href = urlManifest(slug)
  linkManifest.setAttribute('href', href)

  const nome = String(loja?.nome || '').trim()
  if (nome) {
    document.title = nome
    definirTituloApple(nome)
  }

  try {
    const dados = await buscarManifest(href)
    if (atual !== seq) return
    if (!nome && dados?.name) {
      document.title = dados.name
      definirTituloApple(dados.name)
    }
    linkApple.setAttribute('href', iconeApple(dados))
  } catch {
    if (atual === seq) linkApple.setAttribute('href', APPLE_PADRAO)
  }
}

/** Volta ao manifest, ao ícone e ao título padrão do OSGPU. */
export function restaurarPwa() {
  seq++ // descarta respostas de buscas anteriores
  acharLinks()
  linkManifest.setAttribute('href', hrefManifestPadrao)
  linkApple.setAttribute('href', APPLE_PADRAO)
  if (metaApple) {
    metaApple.remove()
    metaApple = null
  }
  document.title = tituloPadrao
}
