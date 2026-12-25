# RunningProject

- Keep the overall project in this directory. Use ordinary physical files and project-relative paths.
- Follow [data/AGENTS.md](data/AGENTS.md) for all data work. Keep collectors, the Python environment, original data, progress, IDs, exports, tests and reports inside `data/`. Preserve Version 1.4 and access restrictions.
- Reserve `website/` for independently buildable and deployable website code. Keep its dependencies and build output there. Never expose local datasets, logs, metadata or credentials through website builds.
- Keep shared documentation here. Review publication rights before sharing any project material. Add other components only when requested.

## Publication

- The physical RunningProject directory is authoritative. Maintain one root repository. Publish only reviewed, approved files. Never commit credentials, machine-specific settings, restricted data, raw responses, exports, logs, identifiers, reports or recovery material.
- Keep acquisition rights separate from redistribution rights. Review new sources, research and third-party licenses before sharing. No project license is selected.
- Test changes, inspect the staged diff and production artifact, and obtain approval before pushing. Approved main pushes run Pages checks and deploy only website/dist. Never run collectors in deployment.
- Get explicit approval for destructive Git operations, history rewriting, visibility changes, domain purchases and DNS changes.
