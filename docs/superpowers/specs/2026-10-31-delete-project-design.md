# Delete project

## Intent and scope

Let the owner permanently delete a project and its Tsumugi workspace from the Projects screen. The workspace includes its database, translations, history, settings, and generated files. Deletion must not modify the game folder, extracted folder, or an installed patch; the patch remains installed and its project record is lost.

## Approaches

- Delete only the workspace and leave the game and patch alone. **Selected:** removes the project without changing the game.
- Delete the workspace and uninstall the patch. This also changes game files and was not selected.
- Archive the project for later recovery. This retains the workspace and requires a separate restore and permanent-delete flow.

## Behavior

Each project on the Projects screen has a Delete action. It opens a confirmation dialog naming the project, stating that its workspace and translation data will be permanently deleted, and that its game and installed patch will be left alone. Cancel closes the dialog; confirming requests deletion. On success, remove the project from the list; on failure, keep it visible and show the error. Prevent duplicate requests while deletion is in progress.

Deletion is a host action, respecting the existing host/LAN host-actions setting. The server refuses deletion while a project job or other operation still owns its resources, or while Dump by playing is unfinished; the user can stop or finish that work first. The server must only remove the intended workspace, safely handle filesystem links and errors, and not follow links into external folders. It must coordinate with concurrent project operations so no worker can recreate or write into a deleted workspace.

## Constraints and verification

Use the existing project, security, job, and dialog conventions. The implementation should cover successful deletion, cancellation, errors, access control, busy projects, external file preservation, and concurrency with focused tests. No undo, archive, patch uninstall, or game-folder cleanup is included.
