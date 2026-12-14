import {build} from '../web/node_modules/vite/dist/node/index.js'
import {writeFileSync} from 'node:fs'
const result=await build({
  configFile:false, publicDir:false, build:{
    write:false,lib:{entry:'quality/viewer.js',formats:['iife'],name:'Viewer'},minify:'esbuild',
    rollupOptions:{output:{inlineDynamicImports:true}}
  }
})
writeFileSync('outputs/quality/viewer.js',result[0].output[0].code)
