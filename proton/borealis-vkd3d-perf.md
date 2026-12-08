# Borealis performance patches for vkd3d-proton

These eight patches apply cleanly in order to vkd3d-proton commit `bfdb811c6d7ccd8c6151f19532654b063a6631f2` after the existing Borealis patch stack (`vkd3d-mutable-null-types.patch` through `vkd3d-latency-critical-threads.patch`):

1. `vkd3d-borealis-device-local-suballoc.patch` (`libs/vkd3d/memory.c`)
   Respect heap `memoryTypeBits` and prefer pure `DEVICE_LOCAL` (non-`HOST_VISIBLE`) memory types in the chunk suballocator so GPU-only render targets and buffers stay on SLC-friendly device memory rather than falling back to host-visible cached types.

2. `vkd3d-borealis-ssbo-32bit-bab.patch` (`libs/vkd3d/device.c`, `libs/vkd3d/device_workarounds.c`)
   Whitelist Borealis/Honeykrisp in `vkd3d_driver_id_wraps_ssbo_32bit_before_robustness()` and enable `VKD3D_SHADER_TARGET_EXTENSION_ASSUME_PER_COMPONENT_SSBO_ROBUSTNESS` when `robustStorageBufferAccessSizeAlignment <= 4`, eliminating `ByteAddressMask` helpers and unlocking vec3 `ByteAddressBuffer` vectorization in `dxil-spirv`.

3. `vkd3d-borealis-push-cbv.patch` (`libs/vkd3d/state.c`)
   Use push descriptors for root CBVs on Borealis when `maxPushDescriptors >= 32` (and `bufferlessPushDescriptors` is advertised with `VK_EXT_descriptor_buffer`), allowing Borealis to lower root CBVs to hardware uniform/IOTO DMA instead of raw BDA loads. `VKD3D_CONFIG=force_raw_va_cbv` remains available as an override.

4. `vkd3d-borealis-pass-continuation-subsets.patch` (`libs/vkd3d/command.c`, `libs/vkd3d/vkd3d_private.h`)
   Extend `vkd3d-borealis-pass-continuations.patch` to recognize `VK_ATTACHMENT_LOAD_OP_NONE` (read-only depth/stencil continuations) alongside `LOAD_OP_LOAD` and match non-empty attachment subsets across consecutive command lists so Borealis render-pass packing can merge them.

5. `vkd3d-borealis-hoist-static-cbv.patch` (`libs/vkd3d/state.c`)
   Enable `VKD3D_HOIST_STATIC_TABLE_CBV` on Borealis when `VKD3D_RAW_VA_ROOT_DESCRIPTOR_CBV` is unset so static single-CBV descriptor tables route through push descriptors and hardware uniform DMA / preamble hoisting.

6. `vkd3d-borealis-copy-desc-vtables.patch` (`libs/vkd3d/device.c`)
   Add specialized `CopyDescriptorsSimple` descriptor-buffer vtables (`128_16_128` and `128_16_64`) matching Borealis AGX3 descriptor sizes via a constant-stride inline helper.

7. `vkd3d-query-reset-hoist-readonly.patch` (`libs/vkd3d/command.c`)
   Ignore read-only query ranges (`flags == 0`, recorded by `ResolveQueryData`) when checking `vkd3d_submission_has_query_reset_hazard()` so `ExecuteCommandLists` batches ending with `ResolveQueryData` still hoist query resets instead of interleaving `vk_query_reset_commands` between consecutive render-pass command buffers.

8. `vkd3d-borealis-general-depth-stencil.patch` (`libs/vkd3d/resource.c`)
   Prefer `VK_IMAGE_LAYOUT_GENERAL` for depth/stencil on Borealis, avoiding per-command-list DSV promote/decay barriers that turn framebuffer-local continuations into ordered barriers on aliasable placed resources.

## Building

Build the ARM64X DLL with vkd3d-proton's `build-arm64x.txt` cross file after applying the patch stack and install `libs/d3d12core/d3d12core.dll` into `files/lib/wine/vkd3d-proton/aarch64-windows/d3d12core.dll`.

Borealis-specific policies remain gated on the Borealis driver/policy and are disabled by `VKD3D_CONFIG=skip_driver_workarounds`.
