import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

const chapters = (label, slugs) => ({ label, items: slugs.map((slug) => ({ slug })) });

export default defineConfig({
  site: 'https://jmichaelburgess.com',
  base: '/logic-skills',
  trailingSlash: 'always',
  integrations: [starlight({
    title: 'logic skills',
    description: 'Claude Code skills for mixing, mastering, recording and writing drums in Logic Pro.',
    social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/grburgess/logic-skills' }],
    customCss: ['@fontsource/michroma', './src/styles/theme.css'],
    components: { ThemeSelect: './src/components/Nothing.astro', ThemeProvider: './src/components/Dark.astro' },
    expressiveCode: { themes: ['github-dark-default'] },
    sidebar: [
      chapters('Start', ['a-song', 'listen', 'samples', 'install']),
      chapters('Your song', ['mix', 'review-page', 'master', 'record', 'drums', 'ask', 'read-a-song']),
      chapters('Who does what', ['advisers', 'safety', 'make-an-adviser']),
      chapters('Under the lid', ['not-proven', 'developers']),
    ],
  })],
});
