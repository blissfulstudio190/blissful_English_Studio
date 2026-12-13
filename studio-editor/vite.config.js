import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';
export default defineConfig({base:'/static/shotstack-editor/',build:{target:'esnext',outDir:fileURLToPath(new URL('../static/shotstack-editor',import.meta.url)),emptyOutDir:true}});
