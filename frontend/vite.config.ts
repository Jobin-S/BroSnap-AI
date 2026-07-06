import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
const version=readFileSync(resolve(__dirname,'../VERSION'),'utf8').trim()
export default defineConfig({ plugins:[react()],define:{__APP_VERSION__:JSON.stringify(version)},server:{ proxy:{'/api':'http://127.0.0.1:8765'} } })
