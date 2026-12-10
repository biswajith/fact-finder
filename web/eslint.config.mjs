// The frontend's lint rules. `npm run lint` runs this from scripts/lint.mjs, which installs ESLint and typescript-eslint beside
// TypeScript 5 in a scratch folder (typescript-eslint cannot use the TypeScript 7 this package builds with).
import js from '@eslint/js';
import globals from 'globals';
import reactHooks from 'eslint-plugin-react-hooks';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  { ignores: ['src/api.gen.ts', 'mock/**', 'node_modules/**', '../src/**', 'test-results/**', 'playwright-report/**'] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ['src/**/*.{ts,tsx}', 'e2e/**/*.ts', 'playwright.config.ts', 'vite.config.ts'],
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    plugins: { 'react-hooks': reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'max-lines-per-function': ['error', { max: 80, skipBlankLines: true, skipComments: true }],
      complexity: ['error', 10],
      'max-depth': ['error', 4],
      'react-hooks/set-state-in-effect': 'off',
      'no-restricted-syntax': ['error', {
        selector: 'JSXAttribute[name.name=/^(UNSAFE_)?style$/][value.type="JSXExpressionContainer"]',
        message: 'No inline styles: use a CSS module.',
      }],
    },
  },
  { files: ['src/**/*.test.{ts,tsx}', 'src/test/**'], rules: { 'max-lines-per-function': 'off' } },
);
