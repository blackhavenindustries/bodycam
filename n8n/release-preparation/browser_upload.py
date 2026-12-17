"""Guarded upload preparation using already authenticated Studio tabs.

Default calls perform read-only preflight. Explicit execution transfers media and
prepares a schedule; it never submits, publishes, or accepts Rumble agreements.
"""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import re

from browser_connections import inspect_context, page_url, unique, run

from visible_hashtags import append_missing_hashtags


def validate(row, now=None):
    if row.get('destination') not in ('tiktok', 'rumble') or row.get('status') != 'ready_for_manual_review' or row.get('issues'):
        raise ValueError('Expected a ready, issue-free TikTok or Rumble manifest row')
    for field in ('video', 'cover'):
        asset = row[field]
        path = Path(asset['path'])
        if not path.is_absolute() or not path.is_file() or path.stat().st_size != asset['bytes'] or asset['bytes'] <= 0:
            raise ValueError(f'{field} missing or changed')
    when = datetime.fromisoformat(row['scheduled_at'].replace('Z', '+00:00'))
    if when.utcoffset() is None or when <= (now or datetime.now(timezone.utc)) or when.second or when.microsecond or when.minute % 5:
        raise ValueError('Schedule must be a future, offset-aware exact five-minute slot')
    if not row.get('description') or (row['destination'] == 'rumble' and not row.get('title')):
        raise ValueError('Required metadata is missing')
    if row['destination'] == 'rumble' and (not isinstance(row.get('category'), str) or not row['category'].strip() or any(c in row['category'] for c in '\"\'') or len(row.get('hashtags', [])) > 10):
        raise ValueError('An explicit Rumble category and at most ten tags are required')
    if row['destination'] == 'rumble' and (len(row['title']) > 100 or len(row['description']) > 5000):
        raise ValueError('Rumble metadata exceeds upstream limits')
    if row['destination'] == 'tiktok' and not timedelta(minutes=20) <= when - (now or datetime.now(timezone.utc)) <= timedelta(days=10):
        raise ValueError('TikTok schedule must be 20 minutes to 10 days ahead')
    return when


def target(context, host, path):
    return unique([p for p in context.pages if page_url(p.url, host, path)], host + path)


def tiktok_caption(row):
    return append_missing_hashtags(row['description'], row.get('hashtags', [])).strip()


def _normal_text(value):
    return ' '.join(value.split())


def verify_studio_posts(context, rows, attempts=3):
    """Read the visible Posts list. Missing or delayed rows never authorize retry."""
    from tiktok_rehearsal import studio_time
    inspect_context(context, 'tiktok')
    page = target(context, 'www.tiktok.com', '/tiktokstudio/content')
    if not rows or not 1 <= attempts <= 5:
        raise ValueError('Expected planned posts and one to five reads')
    for attempt in range(attempts):
        if attempt:
            page.wait_for_timeout(2500)
            page.reload(wait_until='domcontentloaded')
        body = _normal_text(page.locator('body').inner_text())
        results = []
        for row in rows:
            caption = _normal_text(tiktok_caption(row))
            if not caption or row.get('destination') != 'tiktok':
                raise ValueError('Invalid TikTok entry')
            expected = caption + ' ' + studio_time(row['scheduled_at']) + ' Everyone'
            count = body.count(caption)
            status = 'verified' if count == 1 and expected in body else 'hold_for_review'
            results.append({'part': row['part'], 'status': status, 'visible_matches': count})
        if all(r['status'] == 'verified' for r in results):
            break
    return results


def reconcile_tiktok(row, posts, *, account, inventory_complete):
    """Classify a read-only Studio inventory. An incomplete inventory never proves absence."""
    if account != 'donut_dispatch' or inventory_complete is not True or not isinstance(posts, list):
        return {'status': 'ambiguous', 'reason': 'Account or complete inventory is unconfirmed'}
    try:
        expected = datetime.fromisoformat(row['scheduled_at'].replace('Z', '+00:00'))
        if expected.utcoffset() is None:
            raise ValueError()
        caption = _normal_text(tiktok_caption(row))
        if not caption:
            raise ValueError()
        for post in posts:
            if not isinstance(post, dict) or not isinstance(post.get('caption'), str):
                raise ValueError()
    except (ValueError, TypeError, KeyError):
        return {'status': 'ambiguous', 'reason': 'Invalid planned or observed data'}
    matches = [post for post in posts if _normal_text(post['caption']) == caption]
    if not matches:
        return {'status': 'absent'}
    if len(matches) != 1:
        return {'status': 'ambiguous', 'reason': 'Multiple posts have the same caption'}
    post = matches[0]
    try:
        actual = datetime.fromisoformat(post['scheduled_at'].replace('Z', '+00:00'))
        if actual.utcoffset() is None:
            raise ValueError()
    except (ValueError, TypeError, KeyError, AttributeError):
        return {'status': 'ambiguous', 'reason': 'Saved time is missing or ambiguous'}
    if actual != expected or post.get('visibility') != 'Everyone':
        return {'status': 'conflict', 'reason': 'Saved time or visibility differs'}
    return {'status': 'verified', 'id': post.get('id')}


def prepare(context, row, *, execute=False, now=None, posts=None, inventory_complete=False):
    """Preflight by default; execute=True may transfer media and alter Studio UI."""
    when = validate(row, now)
    platform = row['destination']
    inspect_context(context, platform)
    page = target(context, 'www.tiktok.com', '/tiktokstudio/upload') if platform == 'tiktok' else target(context, 'studio.rumble.com', '/home')
    if execute is not True:
        return {'platform': platform, 'status': 'preflight_passed', 'scheduled_at': when.isoformat()}
    if platform == 'tiktok':
        result = reconcile_tiktok(row, posts, account='donut_dispatch', inventory_complete=inventory_complete)
        if result['status'] != 'absent':
            raise ValueError('TikTok inventory must be checked before transfer: ' + result['status'])
        prepare_tiktok(page, row, when)
    else:
        prepare_rumble(page, row, when)
    return {'platform': platform, 'status': 'prepared_not_submitted', 'scheduled_at': when.isoformat()}


def run_row(user_data, row, *, execute=False, now=None, posts=None, inventory_complete=False):
    """Attach to verified Profile 1 and process one row; defaults to read-only."""
    return run(user_data, lambda context: prepare(context, row, execute=execute, now=now, posts=posts, inventory_complete=inventory_complete))


def local_time(page, when):
    zone = ZoneInfo(page.evaluate('Intl.DateTimeFormat().resolvedOptions().timeZone'))
    local = when.astimezone(zone)
    if local.replace(tzinfo=None).replace(tzinfo=zone, fold=1-local.fold).utcoffset() != local.utcoffset():
        raise ValueError('Ambiguous local schedule cannot be safely represented by the Studio UI')
    return local


def prepare_tiktok(page, row, when):
    if page.evaluate('Intl.DateTimeFormat().resolvedOptions().timeZone') != 'America/Chicago':
        raise ValueError('TikTok Studio must use America/Chicago')
    if not 0 < len(tiktok_caption(row)) <= 4000 or page.locator('[role=dialog]').count():
        raise ValueError('Check TikTok caption or unexpected dialog before transfer')
    local = local_time(page, when)
    video = page.locator('input[type=file][accept*="video"]')
    if video.count() != 1 or video.evaluate('(e) => e.files.length'):
        raise ValueError('TikTok file input is not uniquely empty')
    video.set_input_files(row['video']['path'])
    page.get_by_text(re.compile(r'^Uploaded[（(]')).wait_for(state='visible', timeout=43200000)
    if not page.get_by_text(Path(row['video']['path']).name, exact=True).is_visible():
        raise ValueError('TikTok uploaded filename could not be verified')
    caption = tiktok_caption(row)
    description = page.locator('[contenteditable=true]')
    if description.count() != 1:
        raise ValueError('TikTok description field is not unique')
    description.click()
    page.keyboard.press('Control+A')
    page.keyboard.press('Backspace')
    description.evaluate('''(e, text) => {
        const data = new DataTransfer();
        data.setData('text/plain', text);
        e.dispatchEvent(new ClipboardEvent('paste', {clipboardData:data, bubbles:true, cancelable:true}));
    }''', caption)
    if _normal_text(description.inner_text()) != _normal_text(caption):
        raise ValueError('TikTok caption readback does not match')
    page.get_by_text('Edit cover', exact=True).click()
    with page.expect_file_chooser() as chooser:
        page.get_by_role('button', name='Upload cover image', exact=True).click()
    chooser.value.set_files(row['cover']['path'])
    page.get_by_role('button', name='Delete uploaded image', exact=True).wait_for(state='visible')
    page.get_by_role('button', name='Save', exact=True).click()
    if page.locator('img.cover-image').count() != 1:
        raise ValueError('TikTok cover was not confirmed')
    page.locator('input[value=schedule]').check()
    date = page.get_by_label('Select date', exact=True)
    date.click()
    day = local.day
    suffix = 'th' if 10 <= day % 100 <= 20 else {1:'st', 2:'nd', 3:'rd'}.get(day % 10, 'th')
    day_label = f'{local.strftime("%B")} {day}{suffix}, {local.year}'
    page.get_by_role('button', name=re.compile(re.escape(day_label))).click()
    time = page.get_by_label('Select time', exact=True)
    time.click()
    page.get_by_role('button', name=f'Hours {local:%H}', exact=True).click()
    page.get_by_role('button', name=f'Minutes {local:%M}', exact=True).click()
    if time.get_attribute('aria-expanded') == 'true':
        time.click()
    expected_date = f'{local:%b} {day}, {local:%Y}'
    if not page.get_by_text('Everyone', exact=True).is_visible() or _normal_text(description.inner_text()) != _normal_text(caption):
        raise ValueError('TikTok audience or caption changed during preparation')
    if not page.locator('input[value=schedule]').is_checked() or date.inner_text().strip() != expected_date or time.inner_text().strip() != local.strftime('%H:%M'):
        raise ValueError('TikTok schedule readback does not match; do not post')
    # The final Schedule button is deliberately never pressed here.


def prepare_rumble_private(page, item, *, transfer=False, inventory_confirmed_clear=False):
    """Prepare one local batch item. Never accept terms or finish an upload."""
    from rumble_batch import digest
    if not page_url(page.url, 'studio.rumble.com', '/content') or not page.get_by_role(
            'button', name='Open account menu, signed in as @DonutDispatch', exact=True).is_visible():
        raise ValueError('Expected DonutDispatch Studio content page')
    meta = item['metadata']
    if meta.get('scheduled_date') is not None or not meta['title'].strip() or not meta['description'].strip():
        raise ValueError('Expected unscheduled Rumble metadata')
    for key in ('video', 'cover'):
        if digest(Path(item[key]['path'])) != item[key]['sha256']:
            raise ValueError('Rumble asset changed')
    if page.get_by_text(meta['title'], exact=True).count():
        raise ValueError('Possible existing Rumble upload')
    if transfer is not True:
        return 'preflight_only'
    if inventory_confirmed_clear is not True:
        raise ValueError('Review live inventory before transfer')
    row = dict(item, title=meta['title'], description=meta['description'],
               category=meta['category'], hashtags=[tag.lstrip('#') for tag in meta['tags']])
    prepare_rumble(page, row, None)
    return 'private_pending_terms'


def prepare_rumble(page, row, when):
    local = local_time(page, when) if when is not None else None
    # Studio repeats this action across dashboard cards. Match Rumble-Upload's first visible control.
    buttons = page.get_by_role('button', name='Upload video', exact=True)
    button = next((item for item in buttons.all() if item.is_visible()), None)
    if page.locator('[role=dialog]').count():
        raise ValueError('Rumble already has an open dialog')
    if button is None:
        button = page.get_by_role('button', name='Upload Now', exact=True)
        if not button.is_visible():
            page.get_by_role('button', name='Create', exact=True).click()
            button = page.get_by_role('menuitem', name=re.compile('^Upload Video '))
    if local is not None and page.evaluate('Intl.DateTimeFormat().resolvedOptions().timeZone') != 'America/Chicago':
        raise ValueError('Confirm Chicago time before selecting a video')
    button.click()
    dialog = page.locator('[role=dialog]')
    dialog.locator("input[type=file][accept^='video']").set_input_files(row['video']['path'])
    title = dialog.locator("input[placeholder^='Title']")
    title.wait_for(state='visible', timeout=120000)
    title.fill(row['title'])
    description = dialog.locator("textarea[placeholder^='Description']")
    description.fill(row['description'])
    if title.input_value() != row['title'] or description.input_value() != row['description']:
        raise ValueError('Rumble metadata readback does not match')
    # Require the upstream completion signal; do not advance while transfer is pending.
    dialog.locator('[role=status][aria-live]').get_by_text('Checks complete. No issues found.', exact=True).wait_for(state='visible', timeout=43200000)
    thumb = dialog.locator("input[type=file][accept^='image']")
    thumb.set_input_files(row['cover']['path'])
    dialog.locator("img[alt='custom-thumbnail-preview']").wait_for(state='visible', timeout=30000)
    category = row['category']
    selector = dialog.locator("xpath=.//button[img[@alt='Down arrow']]").first
    if selector.inner_text().strip() != category:
        selector.click()
        search = page.locator("input[placeholder='Search']")
        if search.count() and search.is_visible():
            search.fill(category)
        options = page.locator('xpath=//span[normalize-space()="' + category + '" and not(ancestor::button)]')
        if options.count() != 1 or not options.is_visible():
            raise ValueError('Rumble category is unavailable or ambiguous')
        options.click()
    if selector.inner_text().strip() != category:
        raise ValueError('Rumble category readback does not match')
    tags = ','.join(tag.lstrip('#') for tag in row.get('hashtags', []))
    if tags:
        tags_field = dialog.locator("input[placeholder='Add tags']")
        tags_field.fill(tags)
        if tags_field.input_value() != tags:
            raise ValueError('Rumble tags readback does not match')
    if title.input_value() != row['title'] or description.input_value() != row['description']:
        raise ValueError('Metadata changed while processing')
    dialog.get_by_role('button', name='Go to next step', exact=True).click()
    visibility = dialog.locator("xpath=.//button[@aria-expanded and starts-with(normalize-space(), 'Visibility')]")
    if visibility.get_attribute('aria-expanded') == 'false':
        visibility.click()
    if local is None:
        private = dialog.locator("button[role=radio][value='private']")
        private.click()
        if private.get_attribute('aria-checked') != 'true':
            raise ValueError('Private visibility not confirmed. Do not finish.')
        return
    dialog.locator("button[role=radio][value='scheduled']").click()
    field = dialog.locator("input[placeholder='Pick a time']")
    field.click()
    month = local.strftime('%B %Y')
    for _ in range(36):
        shown = page.locator('.react-datepicker__current-month').inner_text().strip()
        if shown == month:
            break
        current = datetime.strptime(shown, '%B %Y')
        direction = 'next' if (local.year, local.month) > (current.year, current.month) else 'previous'
        page.locator('.react-datepicker__navigation--' + direction).click()
    else:
        raise ValueError('Rumble target month unavailable')
    day = page.locator(f'.react-datepicker__day--{local.day:03d}:not(.react-datepicker__day--outside-month)')
    if day.get_attribute('aria-disabled') == 'true':
        raise ValueError('Rumble schedule day unavailable')
    day.click()
    if not page.locator('.react-datepicker').count():
        field.click()
    label = f"{local.hour % 12 or 12}:{local.minute:02d} {'AM' if local.hour < 12 else 'PM'}"
    slot = page.locator('.react-datepicker__time-list-item').get_by_text(label, exact=True)
    if 'disabled' in (slot.get_attribute('class') or ''):
        raise ValueError('Rumble schedule time unavailable')
    slot.click()
    expected = f"{local.strftime('%A, %B %d, %Y')} {local.hour % 12 or 12}:{local.minute:02d}{'AM' if local.hour < 12 else 'PM'}"
    radio = dialog.locator("button[role=radio][value='scheduled']")
    if field.input_value() != expected or radio.get_attribute('aria-checked') != 'true':
        raise ValueError('Rumble schedule readback does not match; do not finish')
