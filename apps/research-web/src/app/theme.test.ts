import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const read = (file: string) => readFileSync(resolve(__dirname, file), 'utf8');
const theme = read('theme.css');

test.each(['globals.css', '../../../ops-web/site.css'])(
  '%s uses the shared type scale for text and controls',
  (file) => {
    const css = read(file);
    const sizes = css.match(/\bfont(?:-size)?:[^;}]+/g) ?? [];
    expect(sizes.length).toBeGreaterThan(0);
    for (const size of sizes) {
      expect(size).toMatch(/var\(--text-|: inherit$/);
    }
    const names = css.match(/--(?:text|weight)-[\w-]+/g) ?? [];
    for (const name of new Set(names)) {
      expect(theme).toContain(name + ':');
    }
  },
);
