import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { openNote, timestamp } from './store.mjs';

const storeModule = new URL('./store.mjs', import.meta.url).href;

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'pi-notes-test-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const cwd = join(root, 'projet é spaces');
  mkdirSync(cwd);
  execFileSync('git', ['init', '-q', cwd]);
  return { root: join(root, 'notes'), cwd };
}

test('Markdown bytes, provenance, reopening, isolation and exclusive writer', t => {
  const options = { ...fixture(t), session: '/sessions/one.jsonl', originWindow: '42' };
  const note = openNote(options);
  t.after(note.close);
  const text = '\n# Pensées\n  café 👩🏽‍💻 漢字\t\n[paste #1 +20 lines]\r\n  ';
  note.save(text);
  assert.equal(readFileSync(note.path, 'utf8'), text);
  assert.equal(note.metadata.repository, options.cwd);
  assert.equal(note.metadata.session, options.session);
  assert.equal(note.metadata.originWindow, '42');
  assert.match(note.metadata.created, /T.*[+-]\d\d:\d\d$/);
  assert.ok(note.metadata.timezone);
  assert.throws(() => openNote(options), /already open/);
  note.close();
  const reopened = openNote(options);
  t.after(reopened.close);
  assert.equal(reopened.text, text);
  assert.equal(reopened.metadata.created, note.metadata.created);
  note.close();
  assert.throws(() => openNote(options), /already open/);
  assert.throws(() => openNote({ ...options, session: '' }), /already open/);
  reopened.close();
  const other = openNote({ ...options, session: '/sessions/two.jsonl' });
  t.after(other.close);
  assert.equal(other.path, note.path);
  assert.equal(other.text, text);
});

test('one note per folder merges older per-session notes once, oldest first', t => {
  const options = fixture(t);
  const cwd = realpathSync(options.cwd);
  const legacy = (name, created, text, lock) => {
    const dir = join(options.root, name);
    mkdirSync(dir, { recursive: true });
    writeFileSync(join(dir, 'origin.json'), JSON.stringify({ cwd, created }));
    writeFileSync(join(dir, 'scratch.md'), text);
    if (lock) writeFileSync(join(dir, '.lock'), String(lock));
    return dir;
  };
  const newer = legacy('p-b', '2026-09-13T12:55:00.000+02:00', 'second', process.pid);
  const older = legacy('p-a', '2026-09-10T07:55:00.000+02:00', 'first\n');
  legacy('p-c', '2026-09-14T00:00:00.000+02:00', '  \n');
  legacy('other', '2026-09-01T00:00:00.000+02:00', 'other folder');
  writeFileSync(join(options.root, 'other', 'origin.json'), JSON.stringify({ cwd: '/elsewhere' }));
  assert.throws(() => openNote(options), /already open/);
  rmSync(join(newer, '.lock'));
  const note = openNote(options);
  assert.equal(note.text, 'first\n\nsecond');
  assert.deepEqual(note.metadata.mergedFrom, [older, newer]);
  assert.equal(readFileSync(join(older, 'scratch.md'), 'utf8'), 'first\n');
  note.save('edited');
  note.close();
  writeFileSync(join(older, '.lock'), String(process.pid));
  const again = openNote(options);
  t.after(again.close);
  assert.equal(again.text, 'edited', 'existing note: legacy notes neither re-merged nor lock-checked');
  assert.deepEqual(again.metadata.mergedFrom, [older, newer]);
});

test('a symlinked folder shares its target folder note', t => {
  const options = fixture(t);
  const link = join(dirname(options.cwd), 'lien');
  symlinkSync(options.cwd, link);
  const note = openNote(options);
  note.save('shared');
  note.close();
  const viaLink = openNote({ ...options, cwd: link });
  t.after(viaLink.close);
  assert.equal(viaLink.text, 'shared');
  assert.equal(viaLink.path, note.path);
});

test('stale lock recovery and visible persistence errors', t => {
  const options = fixture(t);
  const note = openNote(options);
  note.close();
  writeFileSync(join(dirname(note.path), '.lock'), '2147483647');
  const reopened = openNote(options);
  t.after(reopened.close);
  mkdirSync(`${reopened.path}.${process.pid}.tmp`);
  assert.throws(() => reopened.save('must not report saved'));
  assert.equal(readFileSync(reopened.path, 'utf8'), '');
});

test('timezone offsets include negative and half-hour zones', () => {
  const previous = process.env.TZ;
  try {
    process.env.TZ = 'Asia/Kolkata';
    assert.match(timestamp(new Date('2026-01-01T00:00:00Z')), /05:30:00\.000\+05:30$/);
    process.env.TZ = 'America/St_Johns';
    assert.match(timestamp(new Date('2026-01-01T00:00:00Z')), /20:30:00\.000-03:30$/);
  } finally {
    if (previous === undefined) delete process.env.TZ;
    else process.env.TZ = previous;
  }
});
