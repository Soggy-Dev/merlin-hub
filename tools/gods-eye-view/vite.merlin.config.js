/**
 * Local addition for MERLIN, not part of the upstream project. The app's own
 * configuration, plus permission for MERLIN's pages on this computer to frame it.
 * Start with: npx vite --config vite.merlin.config.js
 */
import { defineConfig } from 'vite';
import base from './vite.config.js';
import { merlinFramingPlugin } from './build/merlin-framing.js';

export default defineConfig(async (env) => {
  const config = await (typeof base === 'function' ? base(env) : base);
  return { ...config, plugins: [...config.plugins, merlinFramingPlugin()] };
});
