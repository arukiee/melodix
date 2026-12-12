import { fileURLToPath } from 'node:url';

export default {
  publicDir: false,
  server: { host: '127.0.0.1', port: 5187, strictPort: true, fs: {
    allow: [fileURLToPath(new URL('../../../', import.meta.url))],
  } },
};
