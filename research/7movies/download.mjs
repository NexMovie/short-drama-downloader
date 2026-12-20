import { existsSync, mkdirSync, realpathSync, readFileSync, writeFileSync, renameSync, statSync, rmSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { spawnSync } from 'node:child_process';

const cacheRoot = fileURLToPath(new URL('../downloads/7movies/', import.meta.url));
const partName = (i, ts) => 'parts/' + String(i).padStart(4, '0') + (ts ? '.ts' : i ? '.m4s' : '.mp4');

export function parsePlaylist(text) {
  const lines = text.trim().split(/\r?\n/);
  const maps = lines.filter(line => line.startsWith('#EXT-X-MAP:'));
  const init = maps[0]?.match(/^#EXT-X-MAP:URI="([^"]+)"$/)?.[1];
  const segments = lines.filter(line => line && !line.startsWith('#'));
  const durations = lines.filter(line => line.startsWith('#EXTINF:'))
    .map(line => Number(line.slice(8).split(',')[0]));
  if (lines[0] !== '#EXTM3U' || !lines.includes('#EXT-X-ENDLIST') ||
      maps.length > 1 || (maps.length && !init) || /#EXT-X-(KEY|BYTERANGE|DISCONTINUITY)/.test(text) ||
      !segments.length || segments.length !== durations.length ||
      durations.some(n => !(n > 0 && Number.isFinite(n)))) {
    throw Error('Expected an unencrypted, complete MPEG-TS or fMP4 playlist.');
  }
  const urls = init ? [init, ...segments] : segments;
  if (!urls.every(url => new URL(url).protocol === 'https:')) throw Error('Expected HTTPS media.');
  return { urls, durations, ts: !init };
}

export function firstMinute(playlist) {
  let seconds = 0, count = 0;
  while (seconds < 60 && count < playlist.durations.length) seconds += playlist.durations[count++];
  if (seconds > 75 || count > 60) throw Error('Segments too large or numerous for a one-minute preview.');
  return { ...playlist, urls: playlist.urls.slice(0, count + (playlist.ts ? 0 : 1)),
    durations: playlist.durations.slice(0, count) };
}

export async function mediaPlaylist(text, base, headers, request = fetch) {
  const lines = text.split(/\r?\n/);
  if (!text.includes('#EXT-X-STREAM-INF:')) return text;
  const index = lines.findIndex(line => line.startsWith('#EXT-X-STREAM-INF:')
    && line.includes('RESOLUTION=1280x720'));
  if (index < 0) throw Error('No 720p variant found.');
  const url = new URL(lines[index + 1], base);
  if (url.protocol !== 'https:') throw Error('Expected HTTPS playlist.');
  const response = await request(url, { headers, signal: AbortSignal.timeout(20000) });
  if (!response.ok) throw Error('Playlist HTTP ' + response.status);
  return response.text();
}

export function browserOptions(override, platform = process.platform, exists = existsSync) {
  if (override) {
    if (!exists(override)) throw Error('SEVENMOVIES_BROWSER_PATH does not exist: ' + override);
    return { executablePath: override };
  }
  if (platform === 'linux') {
    const executablePath = ['/opt/google/chrome/chrome', '/usr/bin/google-chrome',
      '/usr/bin/chromium', '/usr/bin/chromium-browser'].find(path => exists(path));
    if (executablePath) return { executablePath };
  }
  return { channel: 'chrome' };
}

// Only refresh via normal player playback when explicitly downloading.
async function discover(id) {
  const { chromium } = await import('playwright-core');
  const browser = await chromium.launch(browserOptions(process.env.SEVENMOVIES_BROWSER_PATH));
  try {
    const page = await browser.newPage({ acceptDownloads: false, serviceWorkers: 'block' });
    page.on('popup', popup => popup.close().catch(() => {}));
    await page.route('**/*', route => {
      const req = route.request();
      if (['media', 'image', 'font'].includes(req.resourceType()) ||
          /\.(m4s|mp4|ts|jpe?g)$/i.test(new URL(req.url()).pathname)) return route.abort();
      return route.continue();
    });
    const [master] = await Promise.all([
      page.waitForResponse(r => {
        const url = new URL(r.url());
        return r.ok() && url.protocol === 'https:' && url.pathname.endsWith('.m3u8') &&
          ((url.pathname.endsWith('/master.m3u8') && url.pathname.includes('/' + id + '/')) ||
           url.hostname === 'img1.hscow.com');
      }, { timeout: 30000 }),
      page.goto('https://7movies.la/movie/' + id + '/watch', { waitUntil: 'domcontentloaded' })
    ]);
    const { referer, 'user-agent': ua, origin } = master.request().headers();
    const ref = referer || new URL(master.frame().url()).origin + '/';
    const text = await mediaPlaylist(await master.text(), master.url(),
      { referer: ref, 'user-agent': ua, ...(origin && { origin }) });
    return { text, headers: { ref, ua, origin } };
  } catch (error) {
    if (/page crashed|target page.*closed/i.test(error.message)) {
      throw Error('The player tab closed or crashed before playlist discovery finished. Check browser logs and available memory, or use a local MCP session where the player works.');
    }
    if (error.name === 'TimeoutError') {
      throw Error('No supported playlist appeared within 30 seconds. Check playback in a regular browser on this host.');
    }
    throw error;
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
    const size = statSync(join(dir, partName(i, playlist.ts)), { throwIfNoEntry: false })?.size;
    if (size) bytes += size;
    else missing.push(i);
  });
  return { bytes, missing };
}

export async function resume(dir, playlist, headers, request = fetch, byteLimit = Infinity) {
  const { missing } = status(dir, playlist);
  for (const [j, i] of missing.entries()) {
    const response = await request(playlist.urls[i], {
      headers: { referer: headers.ref, 'user-agent': headers.ua, ...(headers.origin && { origin: headers.origin }) },
      signal: AbortSignal.timeout(60000)
    });
    if (!response.ok) throw Error('Segment HTTP ' + response.status + '. Try --download --refresh.');
    if (Number(response.headers.get('content-length')) > byteLimit) {
      await response.body.cancel();
      throw Error('Preview media limit reached. Stopped.');
    }
    const chunks = [];
    for await (const chunk of response.body) {
      byteLimit -= chunk.length;
      if (byteLimit < 0) throw Error('Preview media limit reached. Stopped.');
      chunks.push(chunk);
    }
    const data = Buffer.concat(chunks);
    const box = data.toString('ascii', 4, 8);
    if (playlist.ts ? ![0, 188, 376].every(pos => data[pos] === 0x47) :
        i === 0 ? box !== 'ftyp' : !['moof', 'styp', 'sidx'].includes(box)) {
      throw Error('Unexpected media format at segment ' + i);
    }
    save(join(dir, partName(i, playlist.ts)), data);
    if (j % 10 === 0 || j === missing.length - 1) console.log(j + 1, '/', missing.length, 'saved');
  }
}

export function assemble(dir, playlist, output, preview = false) {
  if (existsSync(output)) throw Error('Output already exists: ' + output);
  if (status(dir, playlist).missing.length) throw Error('Missing segments.');
  // Local HLS input keeps ffmpeg offline and preserves the original timestamps.
  const local = ['#EXTM3U', '#EXT-X-VERSION:7',
    '#EXT-X-TARGETDURATION:' + Math.ceil(Math.max(...playlist.durations))];
  if (!playlist.ts) local.push('#EXT-X-MAP:URI="' + partName(0) + '"');
  playlist.durations.forEach((d, i) => local.push('#EXTINF:' + d + ',',
    partName(playlist.ts ? i : i + 1, playlist.ts)));
  local.push('#EXT-X-ENDLIST');
  const input = join(dir, 'local.m3u8');
  save(input, local.join('\n') + '\n');
  const tmp = output + '.' + process.pid + '.partial.mp4';
  const result = spawnSync('ffmpeg', ['-nostdin', '-v', 'error', '-xerror', '-n',
    '-protocol_whitelist', 'file', '-i', input,
    '-map', '0:v:0', '-map', '0:a',
    ...(preview ? ['-t', '60', '-c:v', 'libx264', '-preset', 'veryfast', '-c:a', 'aac'] : ['-c', 'copy']),
    '-movflags', '+faststart', tmp],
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
    download: { type: 'boolean' }, preview: { type: 'boolean' }, refresh: { type: 'boolean' }, json: { type: 'boolean' }
  }});
  const id = positionals[0]?.match(/^https:\/\/7movies\.la\/movie\/(\d+)(?:\/watch)?\/?$/)?.[1]
    ?? (positionals.length === 0 ? '1170608' : null);
  if (!id || positionals.length > 1 || (opts.refresh && !opts.download && !opts.preview) ||
      [opts.json, opts.download, opts.preview].filter(Boolean).length > 1) {
    throw Error('Usage: node research/7movies/download.mjs [movie-url] [--json | --preview | --download] [--refresh]');
  }
  const dir = join(cacheRoot, id);
  const manifest = join(dir, '720p.m3u8');
  const meta = join(dir, 'headers.json');
  const base = join(homedir(), 'Downloads', '7movies-' + id);
  const previewPath = base + '-preview.mp4';
  const fullPath = existsSync(base + '-720p.mp4') ? base + '-720p.mp4' : base + '.mp4';
  const output = opts.preview ? previewPath : fullPath;
  const complete = existsSync(output);
  let playlist = existsSync(manifest) ? parsePlaylist(readFileSync(manifest, 'utf8')) : null;
  if (opts.json) {
    const { missing, bytes } = playlist ? status(dir, playlist) : { missing: [], bytes: 0 };
    const total = playlist?.durations.length ?? 0;
    const saved = total - missing.filter(i => playlist.ts || i > 0).length;
    return console.log(JSON.stringify({
      movie_id: id, quality: playlist && !playlist.ts ? '720p' : 'source', output_path: output,
      preview_path: existsSync(previewPath) ? previewPath : null,
      state: complete ? 'complete' : playlist ? 'paused' : 'not_started',
      saved_segments: saved, total_segments: total || null, cached_bytes: bytes,
      estimated_remaining_bytes: complete ? 0 : saved ? Math.round(bytes / saved * (total - saved)) : null
    }));
  }
  if (complete) return console.log('Already saved:', output);
  if (!opts.download && !opts.preview) {
    console.log('Offline status only. Use --download on Wi-Fi to start or resume.');
    if (!playlist) return console.log('No cached playlist for', id);
  } else if (!playlist || !existsSync(meta) || opts.refresh) {
    const { text, headers } = await discover(id);
    const fresh = parsePlaylist(text);
    if (playlist && (playlist.ts !== fresh.ts || JSON.stringify(playlist.durations) !== JSON.stringify(fresh.durations)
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
  const saved = count - missing.filter(i => playlist.ts || i > 0).length;
  console.log(id, saved, '/', count, 'segments |', Math.round(bytes / 1e6), 'MB cached');
  if (saved) console.log('Estimated remaining media:', (bytes / saved * (count - saved) / 1e9).toFixed(2), 'GB');
  if (!opts.download && !opts.preview) return;
  if (opts.preview) playlist = firstMinute(playlist);
  mkdirSync(join(dir, 'parts'), { recursive: true });
  mkdirSync(join(homedir(), 'Downloads'), { recursive: true });
  await resume(dir, playlist, JSON.parse(readFileSync(meta, 'utf8')), fetch, opts.preview ? 24000000 : Infinity);
  assemble(dir, playlist, output, opts.preview);
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error.message); process.exitCode = 1; });
}
