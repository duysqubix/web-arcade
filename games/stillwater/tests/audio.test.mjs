import test from 'node:test';
import assert from 'node:assert/strict';
import {api} from '../tools/runtime.mjs';

test('a pending audio resume cannot override a later pause or mute',async()=>{
  const audio=new api.BathAudio();
  let resolveResume,gain=-1;
  audio.context={currentTime:0,resume:()=>new Promise(resolve=>resolveResume=resolve)};
  audio.master={gain:{setTargetAtTime:value=>gain=value}};
  audio.setPaused(false);
  const pending=audio.start();
  audio.setPaused(true);
  resolveResume();await pending;
  assert.equal(audio.paused,true);assert.equal(gain,0);
});
