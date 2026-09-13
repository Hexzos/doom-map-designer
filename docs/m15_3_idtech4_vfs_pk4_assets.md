# M15.3 idTech4 VFS and PK4 Assets

> Historical milestone record. For current capabilities and limitations, see
> [M15.10 overview](../README.md). Proposals and older acceptance notes below
> are not declarations that those features are complete in the public candidate.

## Architecture

DMD uses an original, read-only `VirtualFileSystem`. Consumers use canonical virtual paths and never branch on loose-file versus PK4 storage. `DirectoryArchive` indexes ordinary loose files; `Pk4Archive` uses Python's standard-library `zipfile` backend and indexes central-directory metadata without extracting archive contents. An asset read reopens the archive and decompresses only the requested entry, avoiding persistent handles that would prevent mod PK4 replacement.

Paths use forward slashes, have no leading slash or drive, and reject `.`/`..` traversal. Identity is case-insensitive for idTech4 lookup compatibility while the winning source's spelling is preserved. The VFS is read-only and performs no filesystem extraction or game-content writes.

## Game profile and search paths

Game Root is user-local editor configuration and is not stored in portable `.dmd` project files. The portable profile retains the target profile and may retain Base, Mod and Mod Base identifiers.

Search priority is Mod, Mod Base, then Base. Within each scope loose files override packages. PK4 names are sorted case-insensitively and later names override earlier names. Every resolved file retains its winning source and shadowed sources.

## Index, reload and lifetime

The in-memory index stores virtual path, source type/identifier, priority, size, compressed size and timestamp—not contents. `reload()` rebuilds Directory/PK4 metadata and ZIP handles are closed after each operation. Persistent disk metadata caching is deferred until real-install benchmarks justify it; there is no extracted-asset cache. Invalid archives produce local diagnostics. Stored and Deflated ZIP entries are supported. Text prefers UTF-8 and falls back to CP1252.

## Materials, textures and preview

Material Registry enumerates and opens `.mtr` declarations exclusively through VFS. Entries retain virtual declaration path, source, priority and shadowed sources. MAP export still writes only logical material names. Preview resolution recognizes TGA, JPG/JPEG and DDS, including extensionless references; bytes go directly from VFS to Qt's in-memory decoder. Unsupported preview decoding is distinct from a missing material, and unknown authored references remain unchanged. Technical caulk/visportal materials use the same resolution path.

## UI and offline operation

Preferences provides Game Root, Base, optional Mod and Mod Base. Material Browser's **Rescan Game Assets** rebuilds VFS/registry state and reports counts. Source tooltips show virtual provenance without publishing absolute installation paths. A missing Game Root is nonfatal: geometry, technical entities and export remain usable.

## Security, copyright and provenance

Traversal entries, absolute paths and drive paths are rejected and never written. Installed content is read-only. Tests generate synthetic archives dynamically and include no Doom 3 assets. The implementation is DMD original; HellForge/DarkRadiant are architecture references only, and no GPL VFS source was copied. The ZIP backend is Python `zipfile`.

## Validation and known limitations

Historical validation used a local generator (not distributed), the full pytest suite, and the Windows packaging smoke. Real Doom 3 PK4 coverage still needs validation against a user-owned installation. M15.3 does not add shader rendering, model loaders, OBJ/MAP import, Model Browser, PK4 writing, or persistent disk index/thumbnail caches.
