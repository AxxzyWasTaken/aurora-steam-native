# Batch single-descriptor gathers in CopyDescriptors

Apply `vkd3d-desc-gather.patch` to vkd3d-proton commit `bfdb811c6d7ccd8c6151f19532654b063a6631f2` and build its ARM64X DLL using `build-arm64x.txt`. Install the resulting `libs/d3d12core/d3d12core.dll` in the Proton tool's `files/lib/wine/vkd3d-proton/aarch64-windows/` directory alongside its compatible `d3d12.dll` loader.

When `ID3D12Device::CopyDescriptors` gathers multiple single-descriptor source ranges (`src_range_size == 1`) into one contiguous shader-visible destination range for `CBV_SRV_UAV` or `SAMPLER` heaps (non-embedded mutable descriptors, non-QA builds), `d3d12_desc_gather()` copies mapped descriptors on the host and batches any remaining `VkCopyDescriptorSet` records into fewer `vkUpdateDescriptorSets()` calls. Single-element range copies (`count == 1`) normally use the single-descriptor preparation path, with the split resource exception below. Both paths preserve the raw address and any applicable buffer bounds, so a null descriptor clears a replaced buffer’s raw address.

It applies independently of `vkd3d-borealis-queues.patch` and `vkd3d-mutable-null-types.patch` on the same vkd3d-proton revision.

## Split descriptor buffers

For a resource gather with 128-byte typed descriptors and 32-byte raw descriptors, the descriptor-buffer path decodes the destination once. Each source can belong to a different heap. Its set mask selects which banks to copy, preserving the other bank. Each destination slot also receives the source view, type metadata and raw address, including zero when a null descriptor replaces a buffer.

When a range copy breaks down into a single resource descriptor, the same split layout lets a shader-visible destination use the two known bank strides directly. This skips general descriptor preparation for that slot. The mask, metadata and raw address follow the same rules as a multi-source gather. CPU-only destinations keep the general single-copy path. This does not change `CopyDescriptorsSimple`.

Samplers, other strides, embedded descriptors, single mutable sets that also hold raw SSBOs and layouts with buffer offset tables keep their existing paths. The selection uses the device's bindless flags and reported strides. No configuration change is needed.
