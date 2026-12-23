# SlipLearn Android app

This Android project packages the existing public SlipLearn dashboard in an Android WebView.

## Build
The repository GitHub Actions workflow builds a debug APK automatically when Android project files change, or can be run manually from **Actions → Build SlipLearn Android APK → Run workflow**.

After the workflow succeeds, open its run and download the **SlipLearn-Android-debug** artifact.

## Current scope
- Android launcher app named SlipLearn.
- Opens https://sliplearn.streamlit.app/.
- Shows a loading bar and a retry message when the network is unavailable.
- Requires internet access.

## Important
This first Android version is a mobile dashboard wrapper. It does not yet provide native Android camera inference, USB/Bluetooth Arduino control, background sensor streaming, or offline dashboard operation. Those require dedicated native integrations and testing with the actual hardware.
