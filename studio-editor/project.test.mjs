import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createProject} from './project.mjs';
const img='data:image/jpeg;base64,AA==';
test('slide, voice, caption and music remain separate, with real offsets',()=>{
 const p=createProject({images:[img,img],seconds:[4,6],audio:[{start:4,length:5,wav:'AA=='}],music:{length:3,wav:'AA==',volume:.12},cues:[{start:4.1,end:5,text:'Hello',ko:'안녕'}]});
 assert.deepEqual(p.timeline.tracks.map(t=>t.clips.length),[1,2,1,4]);
 assert.equal(p.timeline.tracks[1].clips[1].start,4);
 assert.equal(p.timeline.tracks[2].clips[0].asset.type,'audio');
 assert.equal(p.timeline.tracks[3].clips[3].length,1);
 assert.equal(p.timeline.tracks[0].clips[0].asset.text,'Hello\n안녕');
 assert.deepEqual(p.output.size,{width:540,height:960});
});
test('rejects invalid input and sets landscape output',()=>{
 assert.throws(()=>createProject({images:[img],seconds:[181]}));
 assert.deepEqual(createProject({images:[img],seconds:[4],aspect:'wide'}).output.size,{width:960,height:540});
});
