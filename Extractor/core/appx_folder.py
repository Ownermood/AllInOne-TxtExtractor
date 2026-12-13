"""AppX folder-course reader (folder_contentsv2 tree walk).

Used by mix.v2_new for folder-based AppX courses (e.g. 12MTC course 142, where
the subject walk returns 0 subjects). Pure helper: no pyrogram / config import,
so it can be unit-tested with a fake session.

What it fixes vs the old recursive gather:
- HTTP calls are capped (semaphore) instead of ~1,000 at once.
- Calls are paced under the server's limit; a 429 / 5xx waits exactly the
  server's Retry-After (or a short backoff) and is retried in place, instead
  of being silently dropped, so the TXT isn't quietly partial.
- The folder listing already carries the links, so the per-item
  fetchVideoDetailsById call is only made when the listing item has none.
- FOLDER items are never sent to fetchVideoDetailsById.
- Folders / items that still fail get one last paced re-read, in place;
  only what is still unread after that is reported.

Line building is the old fetch_item_details (same decrypt, same "Title:url" /
"Title:url*key" lines), with one fix: a lecture's attached class-notes PDF
(pdf_link + pdf_encryption_key) is now added; the old code misspelled that key.
"""
import asyncio
import time

DEFAULT_CONCURRENCY = 4
DEFAULT_PACE = 0.1        # seconds between call starts (<= 10 calls/s) when the server is calm
MAX_PACE = 2.0            # slowest pace after repeated busy replies
DEFAULT_TRIES = 10
DEFAULT_RETRY_ROUNDS = 1  # one last paced pass over anything still unread
DEFAULT_COOLDOWN = 0
_LINK_FIELDS = ("download_link", "encrypted_links", "video_id")


def busy_wait(retry_after, attempt):
    """Seconds to wait after a busy reply (429 / 5xx / network error).

    Exactly the server's Retry-After when it gives one (capped at 120s),
    otherwise a short backoff: 2s, 4s, 6s ... at most 15s.
    """
    ra = str(retry_after or "").strip()
    if ra.isdigit():
        return max(1, min(int(ra), 120))
    return min(2 * max(1, int(attempt)), 15)


class Pacer:
    """Keeps calls at a steady pace under the server's limit.

    - Call starts are spaced `interval` apart (shared by all calls).
    - A busy reply (429 / 5xx) pauses every call for exactly the server's
      Retry-After (or a short backoff) and doubles the spacing, so the walk
      slows down instead of hammering a busy server.
    - Each good reply eases the spacing back toward `pace`.
    """

    def __init__(self, pace=DEFAULT_PACE, max_pace=MAX_PACE, clock=time.monotonic,
                 sleep=asyncio.sleep, on_busy=None):
        self.pace = max(0.0, float(pace))
        self.max_pace = max(self.pace, float(max_pace))
        self.interval = self.pace
        self.clock, self.sleep, self.on_busy = clock, sleep, on_busy
        self.next_at = 0.0
        self.pause_until = 0.0
        self.busy_events = 0
        self._lock = asyncio.Lock()

    async def before(self):
        async with self._lock:
            for _ in range(50):  # re-check: a busy reply may extend the pause meanwhile
                now = self.clock()
                wait = max(self.next_at - now, self.pause_until - now, 0.0)
                if wait <= 0:
                    break
                await self.sleep(wait)
            self.next_at = self.clock() + self.interval

    def ok(self):
        if self.interval > self.pace:
            self.interval = max(self.pace, self.interval * 0.9)

    async def busy(self, wait):
        self.busy_events += 1
        self.interval = min(self.max_pace, max(self.interval * 2, 0.25))
        until = self.clock() + wait
        if until > self.pause_until:
            self.pause_until = until
        if self.on_busy:
            try:
                await self.on_busy(wait)
            except Exception:
                pass


async def get_json(session, url, headers, sem, tries=DEFAULT_TRIES, sleep=asyncio.sleep, pacer=None):
    """GET JSON with a concurrency cap, steady pacing and busy-reply retries.

    Returns the parsed dict, or None after `tries` failures / a non-200.
    On 429 / 5xx it waits exactly the server's Retry-After (capped at 120s),
    or a short backoff (2s, 4s, ... max 15s) when none is given, then retries
    in place. Without a pacer it just sleeps that wait.
    """
    for attempt in range(1, tries + 1):
        if pacer:
            await pacer.before()
        wait = None
        try:
            async with sem:
                async with session.get(url, headers=headers) as resp:
                    st = resp.status
                    if st == 429 or st >= 500:
                        wait = busy_wait(resp.headers.get("Retry-After", ""), attempt)
                    elif st != 200:
                        return None
                    else:
                        data = await resp.json(content_type=None)
                        if pacer:
                            pacer.ok()
                        return data if isinstance(data, dict) else None
        except Exception:
            wait = busy_wait("", attempt)
        if attempt == tries:
            break
        if pacer:
            await pacer.busy(wait)
        else:
            await sleep(wait)
    return None


def lines_from_item(data, decrypt, decode_base64):
    """Same output as the old mix.fetch_item_details for one item's data."""
    outputs = []
    vt = data.get("Title", "")
    vl = data.get("download_link", "")
    if vl:
        dvl = decrypt(vl)
        if dvl:
            outputs.append(f"{vt}:{dvl}")
    else:
        for link in data.get("encrypted_links", []) or []:
            a = link.get("path")
            k = link.get("key")
            if a and k:
                k1 = decrypt(k)
                k2 = decode_base64(k1)
                da = decrypt(a)
                if da and k2:
                    outputs.append(f"{vt}:{da}*{k2}")
                    break
            elif a:
                da = decrypt(a)
                if da:
                    outputs.append(f"{vt}:{da}")
                    break

    if data.get("material_type") == "VIDEO":
        for pdf_num in range(1, 3):
            pdf_link = data.get(f"pdf_link{'' if pdf_num == 1 else str(pdf_num)}", "")
            # Field names: pdf_encryption_key / pdf2_encryption_key. The old code
            # built "pdf__encryption_key" for the first one, so a lecture's
            # class-notes PDF was never added to the TXT.
            pdf_key = data.get("pdf_encryption_key" if pdf_num == 1 else f"pdf{pdf_num}_encryption_key", "")
            if pdf_link and pdf_key:
                dp = decrypt(pdf_link)
                dpk = decrypt(pdf_key)
                if dp:
                    if dpk == "abcdefg":
                        outputs.append(f"{vt}:{dp}")
                    else:
                        outputs.append(f"{vt}:{dp}*{dpk}")
    return outputs


def _has_link(item):
    return any(item.get(f) for f in _LINK_FIELDS)


class _Pending:
    """Placeholder for a folder / item that couldn't be read yet (keeps its place)."""
    __slots__ = ("kind", "ref")

    def __init__(self, kind, ref):
        self.kind, self.ref = kind, ref


async def walk_course(session, api_base, course_id, headers, decrypt, decode_base64,
                      concurrency=DEFAULT_CONCURRENCY, on_progress=None, root=None,
                      sleep=asyncio.sleep, retry_rounds=DEFAULT_RETRY_ROUNDS,
                      cooldown=DEFAULT_COOLDOWN, pace=DEFAULT_PACE, clock=time.monotonic):
    """Walk the whole folder tree of an AppX course.

    Returns (lines, stats). Lines keep the listing order (folder by folder;
    a lecture's notes PDF right after its video), which is the order the
    site shows.
    stats: folders, items, folders_failed, items_failed, root_failed, retry_round,
    busy_wait (seconds of the current busy wait, 0 when calm), busy_events.

    Calls are paced (Pacer): a busy reply waits exactly what the server asks
    and is retried in place. A folder or item that still fails after all its
    tries keeps a placeholder in its place; one last paced pass re-reads those
    one call at a time and splices the results back where they belong.
    Only what is still unread after that is counted as failed.
    `root` lets the caller pass an already-fetched root listing dict.
    """
    sem_box = [asyncio.Semaphore(max(1, int(concurrency)))]
    stats = {"folders": 0, "items": 0, "folders_failed": 0, "items_failed": 0,
             "root_failed": False, "retry_round": 0, "busy_wait": 0, "busy_events": 0}

    async def _progress():
        if on_progress:
            try:
                await on_progress(stats)
            except Exception:
                pass

    async def _on_busy(wait):
        stats["busy_wait"] = int(round(wait))
        stats["busy_events"] += 1
        await _progress()

    pacer = Pacer(pace=pace, clock=clock, sleep=sleep, on_busy=_on_busy)

    async def _get(url):
        j = await get_json(session, url, headers, sem_box[0], sleep=sleep, pacer=pacer)
        if j is not None:
            stats["busy_wait"] = 0
        return j

    async def _item(item, counted=False):
        if not counted:
            stats["items"] += 1
        data = item
        if not _has_link(item):
            j = await _get(
                f"{api_base}/get/fetchVideoDetailsById?course_id={course_id}"
                f"&folder_wise_course=1&ytflag=0&video_id={item.get('id')}"
            )
            if j is None:
                return [_Pending("item", item)]
            data = j.get("data") or {}
            if not data:
                return []
        try:
            return lines_from_item(data, decrypt, decode_base64)
        except Exception:
            stats["items_failed"] += 1
            return []

    async def _folder(folder_id, listing=None):
        if listing is None:
            listing = await _get(
                f"{api_base}/get/folder_contentsv2?course_id={course_id}&parent_id={folder_id}"
            )
        if listing is None:
            return [_Pending("folder", folder_id)]
        stats["folders"] += 1
        await _progress()
        tasks = []
        for it in listing.get("data") or []:
            if not isinstance(it, dict):
                continue
            if it.get("material_type") == "FOLDER":
                tasks.append(_folder(it.get("id")))
            else:
                tasks.append(_item(it))
        out = []
        for res in await asyncio.gather(*tasks):
            if res:
                out.extend(res)
        return out

    out = await _folder(-1, listing=root)

    for rnd in range(1, max(0, int(retry_rounds)) + 1):
        if not any(isinstance(e, _Pending) for e in out):
            break
        stats["retry_round"] = rnd
        await _progress()
        if cooldown > 0:
            await sleep(cooldown * rnd)
        sem_box[0] = asyncio.Semaphore(1)  # re-reads go one call at a time
        new_out = []
        for e in out:
            if isinstance(e, _Pending):
                if e.kind == "folder":
                    new_out.extend(await _folder(e.ref))
                else:
                    new_out.extend(await _item(e.ref, counted=True))
            else:
                new_out.append(e)
        out = new_out

    lines = []
    for e in out:
        if isinstance(e, _Pending):
            if e.kind == "folder":
                if e.ref == -1:
                    stats["root_failed"] = True
                else:
                    stats["folders_failed"] += 1
            else:
                stats["items_failed"] += 1
        else:
            lines.append(e)
    return lines, stats
