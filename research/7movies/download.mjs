import { existsSync, mkdirSync, realpathSync, readFileSync, writeFileSync, renameSync, statSync, rmSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { spawnSync } from 'node:child_process';

const cacheRoot = fileURLToPath(new URL('../downloads/7movies/', import.meta.url));
const partName = i => 'parts/' + String(i).padStart(4, '0') + (i ? '.m4s' : '.mp4');

export function parsePlaylist(text) {
  const lines = text.trim().split(/\r?\n/);
  const maps = lines.filter(line => line.startsWith('#EXT-X-MAP:'));
  const init = maps[0]?.match(/^#EXT-X-MAP:URI="([^"]+)"$/)?.[1];
  const segments = lines.filter(line => line && !line.startsWith('#'));
  const durations = lines.filter(line => line.startsWith('#EXTINF:'))
    .map(line => Number(line.slice(8).split(',')[0]));
  if (lines[0] !== '#EXTM3U' || !lines.includes('#EXT-X-ENDLIST') ||
      !init || maps.length !== 1 || /#EXT-X-(KEY|BYTERANGE|DISCONTINUITY)/.test(text) ||
      !segments.length || segments.length !== durations.length ||
      durations.some(n => !(n > 0 && Number.isFinite(n)))) {
    throw Error('Expected an unencrypted, complete fMP4 playlist with one init file.');
  }
  const urls = [init, ...segments];
  if (!urls.every(url => new URL(url).protocol === 'https:')) throw Error('Expected HTTPS media.');
  return { urls, durations };
}

// Only refresh via normal player playback when explicitly downloading.
async function discover(id) {
  const { chromium } = await import('playwright-core');
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage({ acceptDownloads: false });
    page.on('popup', popup => popup.close().catch(() => {}));
    await page.route(/\.(m4s|mp4|ts)(\?|$)/i, route => route.abort());
    const [master] = await Promise.all([
      page.waitForResponse(r => r.ok() && new URL(r.url()).pathname.endsWith('/master.m3u8')
        && r.url().includes('/' + id + '/'), { timeout: 30000 }),
      page.goto('https://7movies.la/movie/' + id + '/watch', { waitUntil: 'domcontentloaded' })
    ]);
    const lines = (await master.text()).split(/\r?\n/);
    const index = lines.findIndex(line => line.startsWith('#EXT-X-STREAM-INF:')
      && line.includes('RESOLUTION=1280x720'));
    if (index < 0) throw Error('No 720p variant found.');
    const { referer, 'user-agent': ua } = master.request().headers();
    const ref = referer || new URL(master.frame().url()).origin + '/';
    const url = new URL(lines[index + 1], master.url());
    const response = await fetch(url, { headers: { referer: ref, 'user-agent': ua },
      signal: AbortSignal.timeout(20000) });
    if (!response.ok) throw Error('Playlist HTTP ' + response.status);
    return { text: await response.text(), headers: { ref, ua } };
  } finally {
    await browser.close();
  }
}

function save(path, data) {
  writeFileSync(path + '.tmp', data, { mode: 0o600 });
  renameSync(path + '.tmp', path);
}

export function status(dir, playlist) {
  let bytes = 0;
  const missing = [];
  playlist.urls.forEach((_, i) => {
    const size = statSync(join(dir, partName(i)), { throwIfNoEntry: false })?.size;
    if (size) bytes += size;
    else missing.push(i);
  });
  return { bytes, missing };
}

export async function resume(dir, playlist, headers, request = fetch) {
  const { missing } = status(dir, playlist);
  for (const [j, i] of missing.entries()) {
    const response = await request(playlist.urls[i], {
      headers: { referer: headers.ref, 'user-agent': headers.ua },
      signal: AbortSignal.timeout(60000)
    });
    if (!response.ok) throw Error('Segment HTTP ' + response.status + '. Try --download --refresh.');
    const data = Buffer.from(await response.arrayBuffer());
    const box = data.toString('ascii', 4, 8);
    if (i === 0 ? box !== 'ftyp' : !['moof', 'styp', 'sidx'].includes(box)) {
      throw Error('Unexpected media format at segment ' + i);
    }
    save(join(dir, partName(i)), data);
    if (j % 10 === 0 || j === missing.length - 1) console.log(j + 1, '/', missing.length, 'saved');
  }
}

export function assemble(dir, playlist, output) {
  if (existsSync(output)) throw Error('Output already exists: ' + output);
  if (status(dir, playlist).missing.length) throw Error('Missing segments.');
  // Local HLS input keeps ffmpeg offline and preserves the original timestamps.
  const local = ['#EXTM3U', '#EXT-X-VERSION:7',
    '#EXT-X-TARGETDURATION:' + Math.ceil(Math.max(...playlist.durations)),
    '#EXT-X-MAP:URI="' + partName(0) + '"'];
  playlist.durations.forEach((d, i) => local.push('#EXTINF:' + d + ',', partName(i + 1)));
  local.push('#EXT-X-ENDLIST');
  const input = join(dir, 'local.m3u8');
  save(input, local.join('\n') + '\n');
  const tmp = output + '.' + process.pid + '.partial.mp4';
  const result = spawnSync('ffmpeg', ['-nostdin', '-v', 'error', '-xerror', '-n',
    '-protocol_whitelist', 'file', '-i', input,
    '-map', '0:v:0', '-map', '0:a:0', '-c', 'copy', '-movflags', '+faststart', tmp],
    { stdio: 'inherit' });
  if (result.status !== 0) {
    rmSync(tmp, { force: true });
    throw result.error || Error('FFmpeg failed. Cached parts retained.');
  }
  renameSync(tmp, output);
  rmSync(input);
  console.log('Saved', output);
}

async function main() {
  const { values: opts, positionals } = parseArgs({ allowPositionals: true, options: {
    download: { type: 'boolean' }, refresh: { type: 'boolean' }, json: { type: 'boolean' }
  }});
  const id = positionals[0]?.match(/^https:\/\/7movies\.la\/movie\/(\d+)\/watch\/?$/)?.[1]
    ?? (positionals.length === 0 ? '1170608' : null);
  if (!id || positionals.length > 1 || (opts.refresh && !opts.download) || (opts.json && opts.download)) {
    throw Error('Usage: node research/7movies/download.mjs [watch-url] [--json | --download [--refresh]]');
  }
  const dir = join(cacheRoot, id);
  const manifest = join(dir, '720p.m3u8');
  const meta = join(dir, 'headers.json');
  const output = join(homedir(), 'Downloads', '7movies-' + id + '-720p.mp4');
  const complete = existsSync(output);
  let playlist = existsSync(manifest) ? parsePlaylist(readFileSync(manifest, 'utf8')) : null;
  if (opts.json) {
    const { missing, bytes } = playlist ? status(dir, playlist) : { missing: [], bytes: 0 };
    const total = playlist?.durations.length ?? 0;
    const saved = total - missing.filter(i => i > 0).length;
    return console.log(JSON.stringify({
      movie_id: id, quality: '720p', output_path: output,
      state: complete ? 'complete' : playlist ? 'paused' : 'not_started',
      saved_segments: saved, total_segments: total || null, cached_bytes: bytes,
      estimated_remaining_bytes: complete ? 0 : saved ? Math.round(bytes / saved * (total - saved)) : null
    }));
  }
  if (complete) return console.log('Already saved:', output);
  if (!opts.download) {
    console.log('Offline status only. Use --download on Wi-Fi to start or resume.');
    if (!playlist) return console.log('No cached playlist for', id);
  } else if (!playlist || !existsSync(meta) || opts.refresh) {
    const { text, headers } = await discover(id);
    const fresh = parsePlaylist(text);
    if (playlist && (JSON.stringify(playlist.durations) !== JSON.stringify(fresh.durations)
        || playlist.urls.some((url, i) => new URL(url).pathname !== new URL(fresh.urls[i]).pathname))) {
      throw Error('Source changed. Keeping old parts separate. Move the cache before restarting: ' + dir);
    }
    mkdirSync(dir, { recursive: true });
    save(manifest, text);
    save(meta, JSON.stringify(headers));
    playlist = fresh;
  }
  const { missing, bytes } = status(dir, playlist);
  const count = playlist.durations.length;
  const saved = count - missing.filter(i => i > 0).length;
  console.log(id, '720p |', saved, '/', count, 'segments |', Math.round(bytes / 1e6), 'MB cached');
  if (saved) console.log('Estimated remaining media:', (bytes / saved * (count - saved) / 1e9).toFixed(2), 'GB');
  if (!opts.download) return;
  mkdirSync(join(dir, 'parts'), { recursive: true });
  mkdirSync(join(homedir(), 'Downloads'), { recursive: true });
  await resume(dir, playlist, JSON.parse(readFileSync(meta, 'utf8')));
  assemble(dir, playlist, output);
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error.message); process.exitCode = 1; });
}
