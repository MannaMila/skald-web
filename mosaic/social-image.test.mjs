import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtemp, mkdir, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test from 'node:test';
import {socialImage} from './social-image.mjs';

test('a new public-domain card uses the independent art asset; licensed photos cannot export', async () => {
  const root = await mkdtemp(join(tmpdir(), 'mosaic-social-test-'));
  try {
    await mkdir(join(root, 'assets/art'), {recursive: true});
    execFileSync('ffmpeg', ['-hide_banner','-loglevel','error','-f','lavfi','-i','color=c=red:s=360x640','-frames:v','1','-y',join(root,'assets/art/test.webp')]);
    const output = join(root,'card.jpg');
    socialImage({id:'test'}, output, root);
    const size = execFileSync('ffprobe',['-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','csv=s=x:p=0',output],{encoding:'utf8'}).trim();
    assert.equal(size,'1200x630');
    assert.throws(()=>socialImage({id:'test',licensed_documentation:{title:'Licensed'}},output,root),/licensed/i);
  } finally {await rm(root,{recursive:true,force:true});}
});
