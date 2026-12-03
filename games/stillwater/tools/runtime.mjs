import {readFile} from 'node:fs/promises';
import {Script, createContext} from 'node:vm';

export const html = await readFile(new URL('../index.html', import.meta.url), 'utf8');
export const scripts = Object.fromEntries([...html.matchAll(/<script id="([^"]+)">([\s\S]*?)<\/script>/g)].map(m => [m[1], m[2]]));
const context = createContext({console, setTimeout, clearTimeout, performance});
new Script(scripts['stillwater-engine']).runInContext(context);
const code = scripts['stillwater-runtime'];
const end = code.indexOf('  // STILLWATER: BROWSER');
if (end < 0) throw new Error('Missing simulation / browser boundary.');
export const api = new Script(code.slice(0, end) + '\nreturn {CELL, EYE, WATER_Y, hash, roomAt, poolsFor, propsFor, cellAt, floorAt, canWalk, movePlayer, visibleCells, makeRoom, World, BathAudio, THREE};\n})();').runInContext(context);
