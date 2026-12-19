# win32u: guard Vulkan VR extension parsers against NULL `getenv()`

`wine-win32u-vulkan-vr-ext-null-guard.patch` changes `dlls/win32u/vulkan.c`.

## Problem

In `dlls/win32u/vulkan.c`, `win32u_vkCreateDevice()` handles
`VK_WINE_openxr_device_extensions` by passing
`getenv("__WINE_OPENXR_VK_DEVICE_EXTENSIONS")` straight into
`parse_device_extensions()`, and `win32u_vkCreateInstance()` handles
`VK_WINE_openxr_instance_extensions` by passing
`getenv("__WINE_OPENXR_VK_INSTANCE_EXTENSIONS")` straight into
`parse_instance_extensions()`.

Neither helper checks `str` for `NULL` before evaluating `*next` in
`for (next = str; *next; next++)`. When a Vulkan application enables one of
those Wine VR extensions without an OpenXR runtime setting the environment
variable (as `BeamNG.drive -gfx vk` does on `Aurora-Proton11-9`), `win32u.so`
faults immediately with `0xc0000005` inside `win32u_vkCreateDevice`
(`ldrb w8, [x20]` on a `NULL` pointer). Setting
`__WINE_OPENXR_VK_DEVICE_EXTENSIONS=""` works around the device-creation crash.

All other `getenv()` calls in `dlls/win32u/vulkan.c`
(`WINE_FULLSCREEN_INTEGER_SCALING`, `WINE_DISABLE_FULLSCREEN_HACK`, and
`VK_WINE_OPENVR_DEVICE_EXTS_PCIID_*` / `VK_WINE_OPENVR_DEVICE_EXTS`) already
guard against `NULL` at their call sites.

## Fix

Return early on `if (!str) return;` at the top of both
`parse_instance_extensions()` and `parse_device_extensions()`.

Guarding both helpers directly:
- fixes the `win32u_vkCreateDevice()` crash when
  `__WINE_OPENXR_VK_DEVICE_EXTENSIONS` is unset;
- fixes the symmetric `win32u_vkCreateInstance()` crash when
  `__WINE_OPENXR_VK_INSTANCE_EXTENSIONS` is unset;
- keeps `VK_WINE_OPENVR_DEVICE_EXTS_PCIID_*` and `VK_WINE_OPENVR_DEVICE_EXTS`
  NULL-safe even if a caller drops its own `if (vr_exts)` check.

## Where it applies

The patch applies cleanly (`git apply --check` and `patch -Np1 -F0`) to:
- `ValveSoftware/wine` commit `981e2f0b9007fd70a6e0ed6119cb18f4164e26f9`
  (the Wine base of `GE-Proton11-9` and `Aurora-Proton11-9`);
- `GE-Proton11-9`'s prepared `dlls/win32u/vulkan.c` (after all 33 GE Wine
  patches touching `dlls/win32u/vulkan.c`);
- `ValveSoftware/wine` `proton_11.0`.

`ValveSoftware/wine` `experimental_11.0` and `bleeding-edge` already include
the `parse_device_extensions()` guard (commit `719ebecc33`), but still lack
the matching guard in `parse_instance_extensions()`.

## Status in distribution packages

No distribution `aurora-proton` package rebuilds `win32u.so` yet (Arch, Fedora,
and NixOS currently rebuild `ntdll.so` and `winepulse.so` only). Distribution
packages will pick up this patch once `win32u.so` is added to their Wine build
targets.

## Using it

1. Apply `wine-win32u-vulkan-vr-ext-null-guard.patch` to the prepared Wine tree
   of the compatibility tool (`patch -Np1 -F0`).
2. Rebuild `dlls/win32u/win32u.so` with the tool's normal Wine configure
   options (including `freetype`, `fontconfig`, and display drivers matching
   GE's `win32u.so` imports/exports).
3. Replace `files/lib/wine/aarch64-unix/win32u.so` in a separate copy of the
   compatibility tool.

The fix belongs in Wine/Proton; this copy is kept until both guards land in the
pinned Proton branch.
