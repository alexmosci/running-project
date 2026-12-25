import { readFileSync } from 'node:fs'
import { defineConfig } from 'vite'

export default defineConfig({
  base: './',
  build: { license: { fileName: 'THIRD-PARTY-NOTICES.txt' } },
  plugins: [{
    name: 'font-license-notices',
    apply: 'build',
    generateBundle() {
      // Vite's bundled JS license inventory excludes CSS font files.
      for (const pkg of ['@fontsource/barlow-condensed', '@fontsource-variable/ibm-plex-sans']) {
        this.emitFile({
          type: 'asset',
          fileName: 'licenses/' + pkg.split('/')[1] + '.txt',
          source: readFileSync('node_modules/' + pkg + '/LICENSE', 'utf8'),
        })
      }
    },
  }],
  server: { fs: { strict: true, allow: ['.'] } },
})
