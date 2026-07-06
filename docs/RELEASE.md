# Release process

1. Ensure the working tree is clean and tests pass.
2. Change the semantic version in the root `VERSION` file.
3. Update release notes and commit the version change.
4. On a Windows x64 release machine, run:

   ```powershell
   .\scripts\build_release.ps1 -ModelSource "D:\Models\buffalo_l"
   ```

5. Run `scripts\check_repo_clean.ps1`.
6. Verify the generated SHA-256 file.
7. Install on a clean Windows VM and test launch, processing, export, shutdown and upgrade.
8. Upload the ignored `release\<version>\` files to an internal drive or GitHub Release.

## Updates

A newer NSIS setup replaces application and sidecar binaries. The installer hooks stop an old backend
before replacement. `%LOCALAPPDATA%\BroSnap` is deliberately untouched, and uninstall also preserves it.

On first launch after an update, Alembic checks the database revision. Before changing an existing
schema it copies `brosnap.db` to `backups\`, retains the three newest migration backups, and then upgrades
in place. Never edit or reorder an already-released migration; add a new revision.

Automatic in-app updates are not enabled in this release. Code signing should be added before broad
external distribution.
