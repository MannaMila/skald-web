import {execFileSync} from 'node:child_process';
import path from 'node:path';

export function socialImage(artwork, output, mosaicDir) {
  if (artwork.licensed_documentation) throw new Error('Licensed photographs cannot be exported as social cards');
  execFileSync('ffmpeg', [
    '-hide_banner', '-loglevel', 'error', '-i', path.join(mosaicDir, 'assets/art', `${artwork.id}.webp`),
    '-vf', 'scale=1200:630:force_original_aspect_ratio=decrease:flags=lanczos,pad=1200:630:(ow-iw)/2:(oh-ih)/2:color=0x14100c',
    '-frames:v', '1', '-y', output,
  ]);
}
