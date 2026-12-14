"""Local clock and calendar helpers for Jarvis."""

import datetime


def local_now():
    return datetime.datetime.now().astimezone()


def time_text(now=None):
    value = now or local_now()
    clock = value.strftime("%I:%M %p").lstrip("0")
    zone = value.tzname()
    return f"It's {clock}" + (f" ({zone})." if zone else ".")


def date_text(now=None):
    value = now or local_now()
    return "Today is " + value.strftime("%A, %d %B %Y") + "."


def local_context(now=None):
    value = now or local_now()
    zone = value.tzname() or value.strftime("UTC%z")
    return value.strftime("%A, %d %B %Y, %I:%M %p") + " " + zone
