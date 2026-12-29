# Changelog

All notable changes to Handset are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Handle two calls: switch between them, resume one on hold, merge them, end one and answer the other, or add a call from the keypad or contacts.
- Call volume, with a slider on the call screen.
- Keyboard shortcuts for everything on the call screen, and `handset --answer`, `--decline` and others to use from system-wide shortcuts.
- **Show Window for Calls** in the menu. Turn it off to keep the window from coming to the front when the phone rings.

### Fixed

- The Contacts tab works from the keyboard and with screen readers: Tab reaches All contacts, the list and its headings, arrow keys read each person, and Enter calls them.
- Enter works on the call buttons, and answering with the keyboard leaves you on Mute instead of nowhere.
- Screen readers no longer say the phone's name again before every button.
- In Contacts, Tab goes through favourites and recent calls in the order you see them, and the arrow keys work on favourites too.
- Enter switches between the Keypad and Contacts tabs, like Space.

## [0.1.5] - 2026-12-26

### Changed

- The Flatpak now runs on KDE 6.12, which includes PySide6, so the download is much smaller.

## [0.1.4] - 2026-12-16

### Added

- Type numbers with the keyboard: digits, * and # press the keypad keys, on the dialer and during a call, and + starts an international number.
- A guide to setting up PipeWire echo cancellation for speakerphone calls. Thanks to curlysanders.

## [0.1.3] - 2026-12-02

### Added

- An A–Z index along the side of All contacts: tap or drag over a letter to jump to its first contact, shown big beside the index while you drag. Only letters that have contacts are shown, and the letter you are at is highlighted. Thanks to WikiCoding.

### Fixed

- Names that start with an accent, like Élio or Ána, now sort with the E's and A's instead of after Z. Names that start with a digit or another script are listed together under # at the end.

## [0.1.2] - 2026-11-28

### Fixed

- Handset no longer crashes at startup on PipeWire 1.6.0 (for example on KDE neon) when a phone is connected: it now reads both formats of PipeWire's telephony replies.
- Dialing and mute now use PipeWire's own telephony interface, which works the same across PipeWire versions. Mute needs PipeWire 1.6 or later; on 1.4, mute from the system sound controls.

## [0.1.1] - 2026-11-26

### Changed

- The FlatPark download is about a quarter of its old size (8 MB instead of 30 MB): it no longer ships FFmpeg and Qt build tools that Handset never uses.
- Release archives are now built and attested by GitHub Actions, so each one can be traced to the tagged source.

## [0.1.0] - 2026-11-24

First release.

### Added

- Answer, decline and end calls from the window or from the notification.
- Dial pad for outgoing calls.
- Caller names, the phone's favourites and recent calls, and a searchable contact list,
  when the phone shares its contacts.
- Mute, keypad tones (DTMF), call waiting and hold.
- Connects the phone for calls only, so media audio stays on the phone.
- Tray icon, and Start at Login through the desktop's background portal.
