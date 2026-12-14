DERIV SMART BISI / SIBI — ANDROID SOURCE PROJECT

This is an Android app source project, not a compiled APK. It provides a Kivy
mobile dashboard and a Python WebSocket scanner based on the supplied V3.4
first-purge rules. No trades are placed.

BUILD APK (requires Linux; easiest with Ubuntu/WSL):
1. Install Python 3, Java JDK 17, and Buildozer prerequisites.
2. In this folder run:
       pip install buildozer
       buildozer android debug
3. The APK will be created under bin/.
4. Copy the APK to your Android phone and install it. Android may ask you to
   allow installation from that file manager.

IMPORTANT LIMITATIONS / CHECKS:
- The app needs an internet connection and access to Deriv's public WebSocket.
- The strategy is not independently backtested or validated by packaging it.
- Historical scanning is limited to the 100 candles requested per timeframe.
- Review the Deriv API endpoint and current API terms before relying on it.
- Android build dependencies and SDK/NDK versions can change; Buildozer may
  require setup adjustments on your build machine.
- Keep the app open while scanning; Android may suspend background activity.


EASIER APK BUILD USING GITHUB ACTIONS:
1. Create a GitHub repository and upload the contents of this project.
2. Open the repository's Actions tab.
3. Select "Build Android APK".
4. Press "Run workflow" (or push to the main branch).
5. Wait for the workflow to finish successfully.
6. Open the completed workflow run and download the
   "Deriv-BISI-SIBI-debug-apk" artifact. Extract it to get the APK.
This workflow builds a debug APK; it is not a Play Store release-signed APK.
