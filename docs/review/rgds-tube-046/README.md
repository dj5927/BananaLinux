# RG DS and Plus 0.8.0.46

Base v0.8.0.45 at b8a4652. The paired Tube source is dj5927/Tube-AIO at 69b76143070a100f8aa717547f69cbe6d0741dc6.
This directory records the local OTA assembly. It requires the archived board-specific .45 packages, the verified .43.7 Tube trial root and kernel set, and the sealed playback image from the Tube build. The normal Buildroot target alone does not generate these packages.

The UI merges the Tube launch and game panel integration with the .45 source. The changed-path lists compare .43 against .43.7 and .45 independently. In the rsync dry run, deletion marks a file present only in the trial. The packer starts from the exact .45 root and copies the Tube set, including the matched kernel modules. It replaces the trial UI with the rebuilt .46 UI and updates the version, boot hook, provisioning script and verity pin. sha256sums includes the two SD payloads. The current firmware checks their hashes on update. On initial boot the background session hook copies them from the retained update after checking the immutable hash. Existing private trial files are kept separately.

Use the local paths in pack.py only in an isolated staging workspace. Run qa.sh for each board with the production .45 updater and regular-file fixtures. Physical device tests remain necessary.
