
[app]
title = Deriv BISI SIBI Scanner
package.name = derivscanner
package.domain = org.derivscanner
source.dir = .
source.include_exts = py,kv,png,jpg
version = 1.0
requirements = python3,kivy,websockets>=14.0
orientation = portrait
fullscreen = 0

[buildozer]
log_level = 2
warn_on_root = 1

[app]
android.permissions = INTERNET
android.api = 35
android.minapi = 23
android.archs = arm64-v8a
