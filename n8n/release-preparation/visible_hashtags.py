"""Check approved visible hashtags independently of platform metadata tags."""
from collections import Counter
import re

HASHTAG = re.compile(r'(?<![\w/#])#\w+', re.UNICODE)


def append_missing_hashtags(copy, hashtags):
    """Preserve legacy assembly while avoiding repeats in the submitted text."""
    seen = {tag.casefold() for tag in HASHTAG.findall(copy)}
    additions = []
    for tag in hashtags:
        key = tag.casefold()
        if key not in seen:
            additions.append(tag)
            seen.add(key)
    return copy + ('\n\n' + ' '.join(additions) if additions else '')


def validate_visible_hashtags(copy, intended, exception=None):
    """Require an explicit approved list and its exact visible hashtag set."""
    if not isinstance(copy, str):
        raise ValueError('visible copy must be text')
    if not isinstance(intended, list) or any(
            not isinstance(tag, str) or not HASHTAG.fullmatch(tag) for tag in intended):
        raise ValueError('hashtags must be a list of #Hashtag strings')
    if exception is not None and (
            not isinstance(exception, str) or not exception.strip() or intended):
        raise ValueError('hashtag_exception requires a reason and an empty hashtags list')
    if not intended and exception is None:
        raise ValueError('empty hashtags list requires an approved hashtag_exception reason')
    expected = {tag.casefold() for tag in intended}
    if len(expected) != len(intended):
        raise ValueError('duplicate entries in intended hashtags')
    visible = Counter(tag.casefold() for tag in HASHTAG.findall(copy))
    missing = [tag for tag in intended if tag.casefold() not in visible]
    extra = sorted(visible.keys() - expected)
    duplicate = sorted(tag for tag, count in visible.items() if count > 1)
    issues = []
    if missing:
        issues.append(f"missing visible hashtags: {', '.join(missing)}")
    if extra:
        issues.append(f"unapproved visible hashtags: {', '.join(extra)}")
    if duplicate:
        issues.append(f"duplicate visible hashtags: {', '.join(duplicate)}")
    if issues:
        raise ValueError('; '.join(issues))
