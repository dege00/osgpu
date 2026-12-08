<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Eye, EyeOff } from 'lucide-vue-next'
import { auth, api, setSession } from '../api'
import { apelidoReservado } from '../utils/apelidos'
import { urlMidia } from '../utils/midia'
import { aplicarPwaLoja, restaurarPwa } from '../composables/usePwaLoja'

const router = useRouter(), route = useRoute()
const erro = ref(''), carregando = ref(false), verSenha = ref(false)
const f = reactive({ username: '', senha: '' })
const loja = ref(null)

// Mídia do login: usa a mídia da loja quando existir; senão cai no padrão da Dukon.
// Com "economia de dados" ou "menos animação", mostra só a imagem parada.
const evitarVideo = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData === true
const celular = window.matchMedia?.('(max-width: 767px)').matches
const videoFalhou = ref(false)
const posterDukon = '/login-dukon-poster.jpg'
const poster = computed(() => urlMidia(loja.value?.login_imagem) || posterDukon)
const urlVideo = computed(() => urlMidia(loja.value?.login_video) || (celular ? '/login-dukon-leve.mp4' : '/login-dukon.mp4'))
const logo = computed(() => urlMidia(loja.value?.logo) || '/logo-dukon.png')
const nome = computed(() => loja.value?.nome || '')
const usarVideo = () => !evitarVideo && !videoFalhou.value

const video = ref(null), tocando = ref(false)
const EVENTOS = ['pointerdown', 'touchstart', 'keydown']
function tocar() {
  const v = video.value
  if (!v) return
  v.muted = true; v.defaultMuted = true; v.loop = true; v.playsInline = true
  const p = v.play()
  if (p && p.catch) p.catch(() => EVENTOS.forEach((e) => window.addEventListener(e, retomar, { once: true, passive: true })))
}
function retomar() { video.value?.play().catch(() => {}) }
function aoVoltar() { if (!document.hidden && video.value?.paused) tocar() }

async function carregarLoja() {
  const slug = String(route.params.slug || '').toLowerCase()
  if (!slug || apelidoReservado(slug)) { router.replace('/login'); return }
  try {
    const dados = await api(`/publico/loja/${encodeURIComponent(slug)}/`)
    if (!dados?.slug) throw new Error('loja vazia')
    loja.value = dados
    aplicarPwaLoja(dados)   // manifest e ícone do app desta loja
  } catch {
    router.replace('/login')
  }
}

onMounted(async () => {
  await carregarLoja()
  tocar()
  document.addEventListener('visibilitychange', aoVoltar)
})
onBeforeUnmount(() => {
  // Ao sair: se entrou numa conta, vale o app da loja dela; senão, o padrão do OSGPU.
  const dono = auth.user?.loja
  if (dono?.slug) aplicarPwaLoja(dono)
  else restaurarPwa()
  document.removeEventListener('visibilitychange', aoVoltar)
  EVENTOS.forEach((e) => window.removeEventListener(e, retomar))
})

async function entrar() {
  erro.value = ''; carregando.value = true
  try {
    const t = await api('/auth/login/', { method: 'POST', body: { username: f.username, password: f.senha } })
    setSession(t)
    setSession({ usuario: await api('/auth/eu/') })
    router.push('/')
  } catch (e) {
    if (e.status === 429 && /throttled/i.test(e.message)) erro.value = 'Muitas tentativas. Aguarde um minuto e tente de novo.'
    else erro.value = e.message === 'No active account found with the given credentials' ? 'Usuário ou senha incorretos.' : e.message
  } finally { carregando.value = false }
}
</script>
<template>
  <div class="lg-pagina">
    <div class="lg-cartao">
      <section class="lg-visual">
        <img class="lg-midia" :src="poster" alt="" />
        <video v-if="usarVideo()" ref="video" class="lg-midia lg-video" :class="{ 'lg-visivel': tocando }" :src="urlVideo" autoplay muted loop
          playsinline webkit-playsinline preload="auto" disablepictureinpicture disableremoteplayback tabindex="-1"
          aria-hidden="true" @playing="tocando = true" @loadeddata="tocar" @error="videoFalhou = true"></video>
        <div class="lg-veu"></div>
        <img class="lg-logo" :src="logo" :alt="nome || 'Dukon'" />
        <p v-if="nome" class="lg-nome">{{ nome }}</p>
        <p v-else class="lg-nome"><span>System</span>OSDukon</p>
      </section>

      <form class="lg-form" @submit.prevent="entrar">
        <h1>Entrar</h1>
        <p class="lg-sub">Acesse o painel da sua assistência.</p>
        <div v-if="erro" class="erro" role="alert">{{ erro }}</div>
        <label>Usuário<input v-model="f.username" autocomplete="username" required /></label>
        <label for="lg-senha-loja">Senha</label>
        <div class="lg-senha">
          <input id="lg-senha-loja" v-model="f.senha" :type="verSenha ? 'text' : 'password'" autocomplete="current-password" required />
          <button type="button" class="lg-olho" :aria-label="verSenha ? 'Ocultar senha' : 'Mostrar senha'" @click="verSenha = !verSenha">
            <component :is="verSenha ? EyeOff : Eye" :size="18" :stroke-width="1.75" aria-hidden="true" />
          </button>
        </div>
        <button class="lg-botao" :disabled="carregando">{{ carregando ? 'Entrando…' : 'Entrar' }}</button>
      </form>
    </div>
  </div>
</template>

<style>
/* Mesmas regras de Login.vue (classes .lg-*), para o login da loja ficar idêntico. */
.lg-pagina {
  min-height: 100dvh; display: grid; place-items: center; padding: 2rem;
  background: radial-gradient(circle at 18% 12%, #ffffff, #E7EAEE 70%);
}
:root.dark .lg-pagina { background: #0A0E0C }
.lg-cartao {
  width: min(1080px, 100%); height: min(620px, calc(100dvh - 4rem)); display: grid; grid-template-columns: 1.3fr 1fr;
  padding: 6px; background: #080B0A; border-radius: 32px; box-shadow: 0 24px 60px rgb(16 24 40 / .22);
}
.lg-visual { position: relative; overflow: hidden; border-radius: 26px 0 0 26px; background: #000 }
.lg-midia { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; pointer-events: none }
.lg-video { opacity: 0; transition: opacity .6s ease }
.lg-video.lg-visivel { opacity: 1 }
.lg-midia::-webkit-media-controls, .lg-midia::-webkit-media-controls-start-playback-button,
.lg-midia::-webkit-media-controls-panel, .lg-midia::-webkit-media-controls-overlay-play-button { display: none !important; -webkit-appearance: none }
.lg-veu { position: absolute; inset: 0; background: linear-gradient(to top, rgb(0 0 0 / .7), transparent 50%), linear-gradient(to bottom, rgb(0 0 0 / .4), transparent 28%) }
.lg-logo { position: absolute; top: 1.5rem; left: 1.75rem; height: 40px; width: auto }
.lg-nome { position: absolute; left: 1.75rem; bottom: 1.75rem; margin: 0; color: #fff; font: 700 clamp(1.7rem, 3.4vw, 2.7rem)/1.05 var(--font-titulo); letter-spacing: -.02em }
.lg-nome span { display: block; font-weight: 400; font-size: .5em; letter-spacing: .08em; opacity: .8; margin-bottom: .35em }
.lg-form {
  position: relative; z-index: 1; margin-left: -26px; border-radius: 26px; background: var(--card); color: var(--ink);
  padding: 2.5rem 2.75rem; display: flex; flex-direction: column; justify-content: center; min-width: 0;
}
.lg-form h1 { font-size: 2rem; margin: 0 0 .25rem; letter-spacing: -.02em }
.lg-sub { margin: 0 0 1.5rem; color: var(--mudo); font-size: .95rem }
.lg-form label { margin-bottom: 1rem }
.lg-form input {
  height: 48px; margin-top: .35rem; padding: 0 1rem; border: 1px solid transparent; border-radius: 14px;
  background: #EEF0F3; color: var(--ink);
}
:root.dark .lg-form input { background: #1E2824 }
.lg-form input:focus { outline: none; border-color: var(--acento); box-shadow: 0 0 0 3px color-mix(in srgb, var(--acento) 25%, transparent) }
.lg-senha { position: relative; margin-bottom: 1rem }
.lg-form label[for=lg-senha-loja] { margin-bottom: 0 }
.lg-senha input { padding-right: 3rem }
.lg-olho { position: absolute; right: .35rem; top: calc(.35rem + 4px); width: 40px; height: 40px; display: grid; place-items: center; border: 0; background: none; color: var(--mudo); cursor: pointer; border-radius: 10px }
.lg-olho:hover { color: var(--ink) }
.lg-botao {
  margin-top: .5rem; height: 50px; border: 0; border-radius: 14px; cursor: pointer; font: 600 1rem var(--font);
  background: #0B0F0E; color: #fff;
}
:root.dark .lg-botao { background: #E8EEEB; color: #0E1311 }
.lg-botao:disabled { opacity: .6; cursor: wait }

@media (max-width: 767px) {
  .lg-pagina { display: block; padding: 0; background: #000 }
  .lg-cartao { display: flow-root; position: relative; width: 100%; height: auto; min-height: 100dvh; padding: 0; border-radius: 0; box-shadow: none; background: #000 }
  .lg-visual { position: absolute; inset: 0 0 auto 0; height: 46dvh; border-radius: 0 }
  .lg-logo { top: 1.1rem; left: 1.25rem; height: 32px }
  .lg-nome { left: 1.25rem; bottom: calc(8dvh + 1.1rem); font-size: 2rem }
  .lg-form {
    margin: 38dvh 0 0; border-radius: 28px 28px 0 0; min-height: 62dvh; justify-content: flex-start;
    padding: 1.75rem 1.5rem calc(1.5rem + env(safe-area-inset-bottom));
  }
}
@media (max-height: 560px) and (min-width: 768px) { .lg-form { padding-block: 1.25rem } }
</style>
