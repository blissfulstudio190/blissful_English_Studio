"""Shared journal responses for audience-authorized posts and comments.

The host resolves identity, filters visibility and supplies an approved display
name. Never pass through arbitrary database fields or client-supplied roles.
"""
import hashlib


def post_key(owner, day):
    return hashlib.sha256(('diary-post:'+owner+':'+day).encode()).hexdigest()


def feed_item(row, viewer, display_name):
    day = row['day']
    own = viewer is not None and viewer == row['owner']
    item = dict(day=day[:10], corrected=row['corrected'], visibility=row['visibility'],
                shared_at=row['shared_at'], topic_title=row['topic_title'],
                display_name=display_name, can_delete=own, post_key=post_key(row['owner'], day),
                likes=row['likes'], liked=bool(row['liked']), comments=row['comments'])
    if own:
        item['edit_entry_id'] = day
    return item


def comment_item(row, viewer, display_name, *, moderator):
    return dict(id=row['id'], display_name=display_name, text=row['text'],
                created=row['created'], likes=row['likes'], liked=bool(row['liked']),
                can_delete=bool(moderator or (viewer is not None and viewer == row['author'])))
