# Changelog

## 1.3.0 (2026-12-15)

- Added a four-function calculator to the widget’s right-click menu. It supports keyboard input, Backspace, and comma-separated thousands with Latin digits.
- Added in-app updates for installed Windows builds. The updater checks stable GitHub Releases, verifies the installer’s SHA-256 digest, installs after confirmation, and reopens the widget. The update button shows when the installed version is current.
- Made Settings scrollable and resizable, with an initial height of about two-thirds of the available screen. Closing or hiding Settings leaves the widget usable.
- Fixed the widget expanding when the calculator is closed. Improved Windows always-on-top behavior without taking keyboard focus from the active app.

## 1.2.0

- Added the glass theme and a theme selector in Settings.

## 1.1.0

- Added Jalali and Gregorian calendar views, Jalali holiday highlights, and month navigation.
- Organized the code into configuration, core logic, and UI modules.

## 1.0.0

- Initial release with multi-city clocks, a stopwatch, and launch at Windows startup.
