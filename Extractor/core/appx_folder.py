"""AppX folder-course reader (folder_contentsv2 tree walk).

Used by mix.v2_new for folder-based AppX courses (e.g. 12MTC course 142, where
the subject walk returns 0 subjects). Pure helper: no pyrogram / config import,
so it can be unit-tested with a fake session.

What it fixes vs the old recursive gather:
- HTTP calls are capped (semaphore) instead of ~1,000 at once.
- Every call waits out 429 / 5xx (Retry-After honoured) instead of being
  silently dropped, so the TXT isn't quietly partial.
- The folder listing already carries the links, so the per-item
  fetchVideoDetailsById call is only made when the listing item has none.
- FOLDER items are never sent to fetchVideoDetailsById.
- Folders / items that still fail are re-read after a cool-down, one call at
  a time, in place; only what is still unread after that is reported.

Line building is the old fetch_item_details (same decrypt, same "Title:url" /
"Title:url*key" lines), with one fix: a lecture's attached class-notes PDF
(pdf_link + pdf_encryption_key) is now added; the old code misspelled that key.
"""
import asyncio

DEFAULT_CONCURRENCY = 4
DEFAULT_RETRY_ROUNDS = 3
DEFAULT_COOLDOWN = 20  # seconds; round n waits n * cooldown
_LINK_FIELDS = ("download_link", "encrypted_links", "video_id")


async def get_json(session, url, headers, sem, tries=6, sleep=asyncio.sleep):
    """GET JSON with a concurrency cap and 429/5xx backoff.

    Returns the parsed dict, or None after `tries` failures / a non-200.
    The wait happens outside the semaphore so other calls keep moving.
    """
    for attempt in range(1, tries + 1):
        wait = None
        try:
            async with sem:
                async with session.get(url, headers=headers) as resp:
                    st = resp.status
                    if st == 429 or st >= 500:
                        ra = (resp.headers.get("Retry-After", "") or "").strip()
                        wait = max(1, min(int(ra), 90)) if ra.isdigit() else min(5 * attempt, 60)
                    elif st != 200:
                        return None
                    else:
                        data = await resp.json(content_type=None)
                        return data if isinstance(data, dict) else None
        except Exception:
            wait = min(3 * attempt, 30)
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
                      cooldown=DEFAULT_COOLDOWN):
    """Walk the whole folder tree of an AppX course.

    Returns (lines, stats). Lines keep the listing order (folder by folder;
    a lecture's notes PDF right after its video), which is the order the
    site shows.
    stats: folders, items, folders_failed, items_failed, root_failed, retry_round.

    A folder or item that still fails after get_json's backoff keeps a
    placeholder in its place. After the main pass, the walk cools down and
    re-reads those one call at a time (up to `retry_rounds` rounds, longer
    cool-down each round), splicing the results back where they belong.
    Only what is still unread after that is counted as failed.
    `root` lets the caller pass an already-fetched root listing dict.
    """
    sem_box = [asyncio.Semaphore(max(1, int(concurrency)))]
    stats = {"folders": 0, "items": 0, "folders_failed": 0, "items_failed": 0,
             "root_failed": False, "retry_round": 0}

    async def _progress():
        if on_progress:
            try:
                await on_progress(stats)
            except Exception:
                pass

    async def _item(item, counted=False):
        if not counted:
            stats["items"] += 1
        data = item
        if not _has_link(item):
            j = await get_json(
                session,
                f"{api_base}/get/fetchVideoDetailsById?course_id={course_id}"
                f"&folder_wise_course=1&ytflag=0&video_id={item.get('id')}",
                headers, sem_box[0], sleep=sleep,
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
            listing = await get_json(
                session,
                f"{api_base}/get/folder_contentsv2?course_id={course_id}&parent_id={folder_id}",
                headers, sem_box[0], sleep=sleep,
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
