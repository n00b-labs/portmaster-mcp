# Git hooks

No path of one machine, no key and no recorded history goes into this repository: not in a file, not in a commit message. Enable once per clone:

    git config core.hooksPath .githooks

| Hook | Refuses |
|---|---|
| `pre-commit` | an absolute machine path (a drive letter, a home or mount path), a private file (`.env`, `*.key`, `*.pem`, `api-key`, `history.db`), the shape of a key (Portmaster, OpenAI, Google, AWS, GitHub, ...), in the index and in the working tree |
| `commit-msg` | a machine path or a key in the message, a subject that is not English, a subject that is not Conventional Commits |
| `pre-push` | all of the above in any commit or annotated tag being pushed |
| `pre-merge-commit`, `pre-applypatch`, `applypatch-msg` | the same for `git merge` and `git am` |
| `post-rewrite` | nothing: it warns after a rebase or amend |

`_paths.sh` holds the patterns and proves them on probe lines before every scan, so a broken pattern refuses instead of passing. The hooks scan themselves too: no literal path or key may appear in this folder.

Not caught: a path in a binary file, a UNC share, and a Portmaster key without the `?read=` or `?write=` after it.

A path inside the repository is written relative to its root. A test that needs a Windows path puts the drive letter in front in code. An example uses a placeholder such as `<REPO>`.

`--no-verify` skips a hook.
