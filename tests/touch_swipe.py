"""A real finger on the screen, for pages opened in Chromium."""


def swipe(page, box, dx=0, dy=0):
    """Drag from the middle of a picture. The browser itself decides what scrolls, as on a phone."""
    touch = page.context.new_cdp_session(page)
    x, y = box['x'] + box['width'] / 2 - dx / 2, box['y'] + box['height'] / 2 - dy / 2
    touch.send('Input.dispatchTouchEvent', dict(type='touchStart', touchPoints=[dict(x=x, y=y)]))
    for step in range(1, 11):
        touch.send('Input.dispatchTouchEvent', dict(type='touchMove', touchPoints=[dict(x=x + dx * step / 10, y=y + dy * step / 10)]))
        page.wait_for_timeout(12)
    touch.send('Input.dispatchTouchEvent', dict(type='touchEnd', touchPoints=[]))
    page.wait_for_timeout(700)
    touch.detach()
