import { copyFile, mkdir } from 'node:fs/promises';

const destination = new URL('./public/ops/', import.meta.url);

await mkdir(destination, { recursive: true });
await Promise.all(
  ['ops.js', 'site.css'].map((name) =>
    copyFile(
      new URL('../ops-web/' + name, import.meta.url),
      new URL(name, destination),
    ),
  ),
);
