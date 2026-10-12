// Tests read the game itself: no second implementation, installed packages or build.
import {readFile} from 'node:fs/promises';
import {Script} from 'node:vm';

export const html=await readFile(new URL('../index.html',import.meta.url),'utf8');
const assetScript=html.match(/<script id="familiar-assets">([\s\S]*?)<\/script>/)?.[1];
export const runtime=html.match(/<script id="familiar-runtime">([\s\S]*?)<\/script>/)?.[1];
if(!assetScript||!runtime)throw new Error('Familiar must contain its inline assets and runtime.');
export const assets=JSON.parse(assetScript.slice('globalThis.STILLWATER_ASSETS='.length,-1));
const boundary=runtime.indexOf('  // FAMILIAR: GAME\n');
if(boundary<0)throw new Error('Missing FAMILIAR: GAME section; cannot isolate the simulation.');

// Everything before GAME is library code, materials, world geometry and audio
// definitions. Stop before DOM setup, so Node can exercise the shipped simulation.
const api=new Script(runtime.slice(0,boundary)+`
  return {
    CELL,UPPER,EYE_HEIGHT,PLAYER_RADIUS,hash,doorway,describeRoom,cellAt,
    canStand,surfaceAt,movePlayer,visibleCells,createRoom,World,setProps,
    createClutter,createPlayStructure,GLTFLoader,
    THREE:{Scene,Group,Box3,Vector3,MeshStandardMaterial}
  };
})();`,{filename:'familiar-inline-simulation.js'}).runInThisContext();

export const {
  CELL,UPPER,EYE_HEIGHT,PLAYER_RADIUS,hash,doorway,describeRoom,cellAt,
  canStand,surfaceAt,movePlayer,visibleCells,createRoom,World,setProps,
  createClutter,createPlayStructure,GLTFLoader,THREE
}=api;
