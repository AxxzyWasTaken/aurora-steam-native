# Batch single-descriptor gathers in CopyDescriptors

Apply `vkd3d-desc-gather.patch` to vkd3d-proton commit `bfdb811c6d7ccd8c6151f19532654b063a6631f2` and build its ARM64X DLL using `build-arm64x.txt`. Install the resulting `libs/d3d12core/d3d12core.dll` in the Proton tool's `files/lib/wine/vkd3d-proton/aarch64-windows/` directory alongside its compatible `d3d12.dll` loader.

When `ID3D12Device::CopyDescriptors` gathers multiple single-descriptor source ranges (`src_range_size == 1`) into one contiguous shader-visible destination range for `CBV_SRV_UAV` or `SAMPLER` heaps (non-embedded mutable descriptors, non-QA builds), `d3d12_desc_gather()` prepares each descriptor copy and flushes batches of `VkCopyDescriptorSet` records through fewer `vkUpdateDescriptorSets()` calls instead of one call per descriptor. Single-element range copies (`count == 1`) also take the single-descriptor preparation path while still copying raw-VA and buffer-bounds auxiliary entries so a null descriptor clears a replaced buffer's raw VA.

It applies independently of `vkd3d-borealis-queues.patch` and `vkd3d-mutable-null-types.patch` on the same vkd3d-proton revision.
