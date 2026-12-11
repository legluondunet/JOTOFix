> Historical analysis. This architecture was superseded by the native Director-derived runtime; OTVDM is no longer planned.

# OTVDM integration audit

Scope: Windows x86 launcher, Wine's own Win16 runtime under Wine, no Apple QuickTime. Upstream inspected at [b88d7f8](https://github.com/otya128/winevdm/commit/b88d7f8736d77baa5710eb0c35f81b489540c1a0). This is an analysis of source, not a successful build or game test.

## Findings

- [otvdm/CMakeLists.txt](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/otvdm/CMakeLists.txt) builds two executable front ends linked to libwine and krnl386; it does not offer a static runtime target.
- [krnl386/CMakeLists.txt](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/krnl386/CMakeLists.txt), [wine/CMakeLists.txt](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/wine/CMakeLists.txt) and [vm86/CMakeLists.txt](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/vm86/CMakeLists.txt) define separate shared modules. Win16 modules include generated exports and assembly; changing their build targets alone cannot merge the runtime.
- [otvdm/winevdm.c](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/otvdm/winevdm.c) lines 670–922 sets process compatibility, can restart the process, loads Win16 GDI, USER, MMSYSTEM and SHELL, launches a task, and enters a message loop. It assumes process ownership and eventual process exit.
- [krnl386/kernel.c](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/krnl386/kernel.c) initializes thunking, DOS memory, Win16 tasks, system/comm/timer modules and dynamically selects a CPU backend, defaulting to vm86.dll. The runtime can terminate the entire host via ExitProcess16.
- [tools/package.ps1](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/tools/package.ps1) packages *.dll16, *.exe16, emulator DLLs, configuration and a redirected Windows directory with generated compatibility stubs. These files are not optional merely because the front end can be merged into another executable.
- [otvdm.ini](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/otvdm.ini) describes a software x86 backend which requires no hypervisor installation. Prefer it for initial compatibility tests. Do not require drivers, Windows optional hypervisor features, administrator privileges or machine-wide registration.
- The [repository license](https://github.com/otya128/winevdm/blob/b88d7f8736d77baa5710eb0c35f81b489540c1a0/LICENSE) is GPL version 2; individual source files such as winevdm.c carry LGPL-2.1-or-later notices. Audit component-level notices and corresponding source obligations before redistribution. No upstream code or binaries have been copied into this repository.

## Integration strategy

Keep the existing single Windows x86 distribution target. The preferred engineering experiment is to combine the OTVDM front end with the Rust launcher, while retaining the upstream module boundaries until proven unnecessary. Static integration of all runtime code is not yet demonstrated.

Use a separate worker process running the same JOTOFix.exe for any eventual native OTVDM entry point. This isolates process-exit behavior and global state from installation/verification. A private worker mode is a proposal, not a working interface. It must not be callable on Wine. It must only launch the verified installed game, never arbitrary executables.

If a complete static build is impractical, investigate a specialized DLL front end in game/ and the required supporting modules, keeping the distribution as one self-contained installer. Any deviation from the approved flat layout must be reviewed before implementation. Do not rename upstream binaries or hide their dependencies.

## Validation gates

1. Confirm the Windows x86 build and actual host selection under Wine and native Windows.
2. Collect --inspect-iso and --inspect-imports output from the original French CD. Static imports are not exhaustive; runtime tracing may be necessary.
3. Build the unchanged upstream software backend in a development environment, test a benign Win16 program, then test the original game without Apple QuickTime.
4. Establish which startup failures are runtime issues versus missing multimedia functions. Record them before changing the runtime.
5. Prototype a worker-mode entry point; verify process lifetime, shutdown, paths, and no global registration. Retain the original module names and loader semantics initially.
6. Only after a functioning baseline, test dependency removal or static linking one component at a time. Review licenses and reproducible source/build packaging before distributing OTVDM.

Wine tests must verify that the OTVDM branch is never initialized. No game files or proprietary runtime files may be committed.
