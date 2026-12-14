import js from '@eslint/js'
import globals from 'globals'
import ts from 'typescript-eslint'
import vue from 'eslint-plugin-vue'
export default [
  js.configs.recommended,
  ...ts.configs.recommended,
  ...vue.configs['flat/essential'],
  {languageOptions:{globals:globals.browser}},
  {files:['**/*.vue'], languageOptions:{parserOptions:{parser:ts.parser}},rules:{'vue/multi-word-component-names':'off'}}
]
