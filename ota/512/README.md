The public JSON in this directory is the dedicated OTA channel for devices starting
from the 0.5.3.6.82 full image and 512 MiB A/B slots. The 82 release has no OTA.
Future releases keep the normal banana-BOARD-VERSION.update.tar filename and use
SHA256SUMS-512-BOARD.txt (no unsuffixed checksum aliases). Once all remote assets
are verified, refresh this feed from the GitHub release API with
tools/make-ota512-feed.py and push the updated JSON on feature/dscore-rga.
Keep the filename and checksum naming rules so legacy clients can't offer
new updates. The eMMC same-version online repair uses the new checksum name.
