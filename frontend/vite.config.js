import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// base: './' обеспечивает корректную работу путей при публикации на GitHub Pages
export default defineConfig({
  plugins: [react()],
  base: './',
});
