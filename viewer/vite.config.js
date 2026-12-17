import { defineConfig } from 'vite';
import fs from 'node:fs';
import path from 'node:path';

const crossOriginIsolation = {
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Embedder-Policy': 'require-corp',
};

function serveVideosPlugin() {
  const outputDir = path.resolve(__dirname, '../../output');
  return {
    name: 'serve-videos',
    configureServer(server) {
      server.middlewares.use('/videos', (req, res, next) => {
        const cleanUrl = req.url.split('?')[0].replace(/^\//, '');
        const filePath = path.join(outputDir, decodeURIComponent(cleanUrl));
        if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
          const stat = fs.statSync(filePath);
          const range = req.headers.range;
          if (range) {
            const parts = range.replace(/bytes=/, "").split("-");
            const start = parseInt(parts[0], 10);
            const end = parts[1] ? parseInt(parts[1], 10) : stat.size - 1;
            res.writeHead(206, {
              'Content-Range': `bytes ${start}-${end}/${stat.size}`,
              'Accept-Ranges': 'bytes',
              'Content-Length': (end - start) + 1,
              'Content-Type': 'video/mp4',
              'Access-Control-Allow-Origin': '*',
            });
            fs.createReadStream(filePath, { start, end }).pipe(res);
          } else {
            res.writeHead(200, {
              'Content-Length': stat.size,
              'Content-Type': 'video/mp4',
              'Accept-Ranges': 'bytes',
              'Access-Control-Allow-Origin': '*',
            });
            fs.createReadStream(filePath).pipe(res);
          }
        } else {
          next();
        }
      });
    }
  };
}

function servePublicLargeAssetsPlugin() {
  const publicDir = path.resolve(__dirname, 'public');
  return {
    name: 'serve-public-large-assets',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const cleanUrl = (req.url || '').split('?')[0].replace(/^\//, '');
        if (!cleanUrl.endsWith('.ksplat') && !cleanUrl.endsWith('.ply')) {
          return next();
        }
        const filePath = path.resolve(publicDir, decodeURIComponent(cleanUrl));
        if (!filePath.startsWith(publicDir + path.sep)) {
          return next();
        }
        if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
          const stat = fs.statSync(filePath);
          res.writeHead(200, {
            'Content-Length': stat.size,
            'Content-Type': 'application/octet-stream',
            'Cache-Control': 'no-cache',
            ...crossOriginIsolation,
          });
          fs.createReadStream(filePath).pipe(res);
          return;
        }
        next();
      });
    },
  };
}

export default defineConfig({
  plugins: [serveVideosPlugin(), servePublicLargeAssetsPlugin()],
  server: {
    headers: crossOriginIsolation,
    watch: {
      ignored: ['**/*.ksplat', '**/*.ply', '**/*.db', '**/sparse/**']
    }
  },
  preview: { headers: crossOriginIsolation },
});
