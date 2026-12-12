# D3D11 allocation failures

Apply [dxvk-storage-oom.patch](dxvk-storage-oom.patch) to DXVK
`71ec7b5be6c517db39bcca4d38f38a63f6ddbc56` from GE-Proton11-9. The patch
is independent of the event-query routing changes. The older guarded Wine
source lock specifies a different DXVK revision.

When the Vulkan driver declines an allocation, DXVK can exhaust its fallback
memory types and return empty storage. Buffer and image constructors now
check that result before using it and publish only initialized resources to
the allocator. If this happens during D3D11 buffer or texture creation,
including an initial staging upload, the call returns `E_OUTOFMEMORY` with
a null output pointer. The application still needs to handle that error.
Vulkan creation and binding errors that already throw `DxvkError` keep
their existing handling. An internal allocation outside the D3D11 handlers
can still terminate the process.

If DXVK cannot replace an existing image for an inline copy, the normal copy
path can use the original image. A failed resolve rename leaves the resolve
pending for the regular path. A failed buffer discard during an out-of-order
transfer keeps the transfer on the execution command buffer.

Some framebuffer and compute copies require the new image usage. If DXVK
cannot add it, those paths log an error and skip the copy. Continued memory
pressure can produce repeated allocation diagnostics.

For a GE-Proton11-9-aarch64 package, the normal ARM64X DLL goes in
`files/lib/wine/dxvk/aarch64-windows/d3d11.dll`. Proton can refresh the
prefix from that file at launch. Leave the other architectures unchanged.

## Regression test

Use a clean DXVK checkout with its pinned submodules initialized. Set
`repo` to the absolute path of this repository and `out` to a new scratch
directory outside both trees. Run from the DXVK root with LLVM-MinGW
supporting ARM64X, Meson, Ninja and glslang on PATH.

```sh
mkdir -p "$out/normal" "$out/inject"
git apply "$repo/proton/dxvk-storage-oom.patch"
meson setup "$out/build" --cross-file "$repo/tests/dxvk-arm64x.txt" \
    --buildtype release -Db_ndebug=true -Denable_d3d9=false -Denable_d3d8=false
ninja -C "$out/build" src/d3d11/d3d11.dll
llvm-strip --strip-all -o "$out/normal/d3d11.dll" "$out/build/src/d3d11/d3d11.dll"
x86_64-w64-mingw32-clang++ -std=c++17 -O2 -static "$repo/tests/dxvk-storage-oom.cpp" \
    -ld3d11 -ld3dcompiler -o "$out/check.exe"
```

The [test fixture](../tests/dxvk-storage-oom-inject.patch) deliberately
fails selected resource requests. Keep the second DLL isolated from games
and packages. Remove the fixture before any further builds.

```sh
git apply "$repo/tests/dxvk-storage-oom-inject.patch"
ninja -C "$out/build" src/d3d11/d3d11.dll
llvm-strip --strip-all -o "$out/inject/d3d11.dll" "$out/build/src/d3d11/d3d11.dll"
git apply -R "$repo/tests/dxvk-storage-oom-inject.patch"
```

Use a disposable initialized GE-Proton11-9 ARM64EC prefix with matching
DXGI and a working Vulkan driver. Set the usual Proton environment,
including `STEAM_COMPAT_DATA_PATH` pointing at the disposable directory,
and set `proton` to the Proton launcher file. Run each mode in a fresh
process. Verify the DXVK log marker in the injection run because some
drivers never try the inline copy.

```sh
set -eu
for mode in normal inject; do
    install -m755 "$out/$mode/d3d11.dll" \
        "$STEAM_COMPAT_DATA_PATH/pfx/drive_c/windows/system32/d3d11.dll"
    WINEDLLOVERRIDES='d3d11,dxgi=n' DXVK_LOG_LEVEL=info DXVK_LOG_PATH="$out/$mode" \
        userpages 4k python3 "$proton" runinprefix "$out/check.exe" "$mode"
done
grep -F 'Test: denied storage usage for inline copy' "$out/inject/check_d3d11.log"
```

Each run must pass 17 checks. Two rounds exercise a vertex buffer, its
staging upload, three texture dimensions, an invalid descriptor, and
successful buffer and image creation after the failures. The final check
reads all 319 × 64 pixels back from a render-target copy. In injection mode,
all ten failed creations must return `0x8007000e` with null output. Invalid
buffer descriptors with zero size must still return `0x80070057`.
