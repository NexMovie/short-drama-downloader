import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { assemble, parsePlaylist, resume, status } from './download.mjs';

test('reject unsupported playlists', () => {
  const list = '#EXTM3U\n#EXT-X-MAP:URI="https://example.invalid/init.mp4"\n' +
    '#EXTINF:1,\nhttps://example.invalid/1.m4s\n#EXT-X-ENDLIST';
  assert.throws(() => parsePlaylist(list.replace('#EXT-X-ENDLIST', '')));
  assert.throws(() => parsePlaylist(list.replace('#EXTINF', '#EXT-X-KEY:METHOD=AES-128\n#EXTINF')));
  assert.throws(() => parsePlaylist(list.replace('https:', 'file:')));
});

test('offline interrupted transfer resumes and produces a decodable MP4', async t => {
  const dir = mkdtempSync(join(tmpdir(), 'sevenmovies-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  mkdirSync(join(dir, 'parts'));
  execFileSync('ffmpeg', [
    '-v', 'error', '-f', 'lavfi', '-i', 'color=c=blue:size=128x96:rate=10:duration=3',
    '-f', 'lavfi', '-i', 'sine=frequency=440:duration=3', '-c:v', 'libx264', '-g', '10',
    '-c:a', 'aac', '-f', 'hls', '-hls_time', '1', '-hls_segment_type', 'fmp4', 'test.m3u8'
  ], { cwd: dir });
  const list = parsePlaylist(readFileSync(join(dir, 'test.m3u8'), 'utf8')
    .replace('URI="init.mp4"', 'URI="https://example.invalid/init.mp4"')
    .replace(/^test\d+\.m4s/gm, 'https://example.invalid/$&'));
  const calls = [];
  const local = async url => {
    calls.push(url);
    const file = new URL(url).pathname.slice(1);
    return new Response(readFileSync(join(dir, file)));
  };
  await assert.rejects(resume(dir, list, {}, async url => {
    if (url === list.urls[2]) throw Error('paused');
    return local(url);
  }), /paused/);
  assert.deepEqual(status(dir, list).missing, [2, 3]);
  await resume(dir, list, {}, local);
  assert.deepEqual(calls, list.urls);
  const output = join(dir, 'test.mp4');
  assemble(dir, list, output);
  execFileSync('ffmpeg', ['-v', 'error', '-xerror', '-i', output, '-map', '0:v', '-map', '0:a', '-f', 'null', '-']);
  assert.throws(() => assemble(dir, list, output), /already exists/);
});
