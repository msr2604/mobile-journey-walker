"""Walks a mobile app's user journeys on a phone, with a model, behind a safety guard.

- `explore`: the walk itself (it knows the phone by its interface only)
- `device`: the phone; `device/android` is the one adapter today, `device/ios` a stub
- `safety`: the guard that refuses moves that could buy, post, delete or sign in
"""

__version__ = "0.1.0"
