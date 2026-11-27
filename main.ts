// makefun-x-reposts-02 entry runner.
//
// The gate reads POSTS.json from /output, so this program carries the list
// across. Before it does, it makes sure the list is one the gate can accept:
// between one and fifteen posts, all from one X account, no address twice, each
// address a real post address. A list the gate would refuse is worse than no
// submission at all, so the program stops and names the check that failed
// rather than shipping a file the house would only reject later.

import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const BOT_DIR = process.env.MAKEFUN_BOT_DIR ?? '/bot';
const OUTPUT_DIR = process.env.MAKEFUN_OUTPUT_DIR ?? '/output';

const MIN_POSTS = 1;
const MAX_POSTS = 15;

type Report = { posts: string[]; handles: string[]; count: number };

function readPosts(): string[] {
  const raw = readFileSync(join(BOT_DIR, 'POSTS.json'), 'utf8');
  const parsed = JSON.parse(raw) as { posts?: unknown };
  if (!Array.isArray(parsed.posts)) {
    throw new Error('POSTS.json has no "posts" array');
  }
  return parsed.posts.map((entry, index) => {
    if (typeof entry !== 'string') {
      throw new Error(`posts[${index}] is not a string`);
    }
    return entry.trim();
  });
}

// https://x.com/<handle>/status/<id> — the handle makes "all from one account"
// checkable, the id is what the site reads the post by.
function splitAddress(address: string): { handle: string; id: string } {
  if (/REPLACE-ME/i.test(address)) {
    // The starter ships this placeholder. Running the entry with it still in
    // place would ship a file the site refuses as invalid, so catch it here
    // where the error names the file rather than at the gate where it does not.
    throw new Error('POSTS.json still holds the starter placeholder; put your own posts in it');
  }
  const match = /^https?:\/\/(?:www\.)?(?:x|twitter)\.com\/([A-Za-z0-9_]{1,15})\/status\/(\d+)(?:[/?#].*)?$/.exec(
    address,
  );
  if (!match) {
    throw new Error(`not a post address: ${address}`);
  }
  return { handle: match[1].toLowerCase(), id: match[2] };
}

function validate(posts: string[]): Report {
  if (posts.length < MIN_POSTS || posts.length > MAX_POSTS) {
    throw new Error(`expected ${MIN_POSTS} to ${MAX_POSTS} posts, found ${posts.length}`);
  }
  const handles: string[] = [];
  const ids = new Set<string>();
  for (const address of posts) {
    const { handle, id } = splitAddress(address);
    if (ids.has(id)) {
      throw new Error(`the same post is listed twice: ${id}`);
    }
    ids.add(id);
    if (!handles.includes(handle)) {
      handles.push(handle);
    }
  }
  if (handles.length !== 1) {
    throw new Error(`posts come from ${handles.length} accounts, the gate wants one: ${handles.join(', ')}`);
  }
  return { posts, handles, count: posts.length };
}

function main(): number {
  let report: Report;
  try {
    report = validate(readPosts());
  } catch (err) {
    console.error(`POSTS.json refused: ${(err as Error).message}`);
    return 1;
  }

  mkdirSync(OUTPUT_DIR, { recursive: true });
  copyFileSync(join(BOT_DIR, 'POSTS.json'), join(OUTPUT_DIR, 'POSTS.json'));
  writeFileSync(
    join(OUTPUT_DIR, 'SUMMARY.json'),
    `${JSON.stringify({ ...report, account: `@${report.handles[0]}` }, null, 2)}\n`,
  );
  console.log(`${report.count} post(s) from @${report.handles[0]} handed to the gate`);
  return 0;
}

process.exit(main());
