import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const alvoApi = env.API_PROXY || 'http://localhost:8000'  // troque em frontend/.env.development se a API estiver em outro lugar
  // '^/vitrine/' (com a barra): uma loja de apelido "vitrine-x" continua no SPA
  const proxy = command === 'serve'
    ? Object.fromEntries(['/api', '/media', '/admin', '^/vitrine/'].map((rota) => [rota, { target: alvoApi, changeOrigin: false }]))
    : undefined

  return {
    plugins: [
      vue(),
      tailwindcss(),
      VitePWA({
        registerType: 'autoUpdate',
        manifest: {
          name: 'OSGPU', short_name: 'OSGPU', lang: 'pt-BR',
          description: 'Gestão para assistência técnica',
          theme_color: '#13201C', background_color: '#F3F4EF', display: 'standalone', start_url: '/',
          icons: [
            { src: '/pwa-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
            { src: '/pwa-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
            { src: '/pwa-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          ],
        },
        // /api e /media nunca caem no index.html (manifest e ícones por loja vêm do backend);
        // /vitrine/<slug>/ é a página pública feita pelo Django.
        // todo o resto, inclusive /<slug>, usa o index do SPA.
        workbox: { navigateFallbackDenylist: [/^\/api/, /^\/media/, /^\/admin/, /^\/vitrine\//] },
      }),
    ],
    server: { host: true, proxy },
  }
})
