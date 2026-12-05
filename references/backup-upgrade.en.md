# Backup, restore, upgrades, and removal

[简体中文](backup-upgrade.md) | **English**

Author: 张怀森｜大冰的小屋

Built through the author's ongoing iterations and improvements to the live capture workflow.

[Documentation home](../README.en.md) · [Daily operations](operations.en.md) · [Troubleshooting](troubleshooting.en.md)

## Stop safely before copying

Confirm no live recording needs to continue, then run **停止工作台.command** in the runtime directory. Wait for the service and all dedicated browsers to exit. Copying a live SQLite database can miss data still in its WAL.

In Finder, copy the **entire runtime directory** to a private backup location. The default is `~/Applications/LiveMonitorWorkbench`. If you configured external recording folders, back those up too and record their original paths. `data/` holds account settings, comments, indexes, and login sessions. Preserve videos and the database together to retain playback associations.

Backups contain private data and potentially usable login sessions. Store them in a protected personal location, never a public repository. Copying just one `.sqlite3` file does not establish a complete backup.

## Restore and move

Restoring to the original runtime path is simplest. Ensure no instance is running at the destination. Keep the previous copy until restored data has been checked with a matching application version and dependencies.

Virtual environments and startup settings can embed old paths. Moving `.venv` to another computer or folder is not a fresh installation. The database can also retain absolute media paths. Rebuild dependencies and inspect media paths and any LaunchAgent rather than guessing at bulk database edits.

Verify accounts and pause states, the library, audio / video playback, and comment associations after restoration. The platform may require a new login. Visible historical media does not establish readiness to capture a new live session.

## Two separate upgrades

- **Skill documentation:** Git users should review local changes, then use `git pull --ff-only` inside the skill directory. This updates the instructions and source template, not the running application.
- **Runtime application:** stop and back up first, then install the target version into a new empty directory. The installer does not overwrite an old installation. Updating the template does not migrate data; keep the old installation and plan account, media-path, and data migration separately, then validate.

There is currently no automatic migration or one-click rollback. Keep a previous-version backup and do not remove it or its media before confirming the replacement works.

## Remove without losing needed data

1. If login startup is enabled, disable it in the original workbench's **采集设置** (Capture settings).
2. Run its stop script and wait for exit.
3. Back up needed runtime data and external recordings.
4. Only then remove the runtime and skill directories yourself. Removing the runtime loses its contained data; removing the Skill does not stop an existing service.

Do not move or delete an installation while startup configuration still points to it. Deleting a browser bookmark does not uninstall the application.
