# Changelog

All notable changes to Handset are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Settings, in the menu, to choose the speaker and microphone calls use instead of the system default. A change applies to a call in progress too.
- The call screen and Settings show the call's audio quality: narrowband (CVSD), wideband (mSBC) or super-wideband (LC3-SWB). Turn off **Show the Bluetooth codec** in Settings to hide it.
- A guide to setting up PipeWire echo cancellation for speakerphone calls.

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
