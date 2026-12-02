# Skip fence-worker waits for timeline values already observed

Apply `vkd3d-fence-worker-skip-observed-wait.patch` to vkd3d-proton commit `bfdb811c6d7ccd8c6151f19532654b063a6631f2`. It applies with zero fuzz on its own, after the other carried vkd3d-proton patches (including `vkd3d-direct-fence-wait.patch` where that is carried) and alongside `vkd3d-latency-critical-threads.patch`. It also applies to `71cae091b06571e51446cf2a937f0b04c237c04d`, the revision in the GPUBench D3D12 kit. It changes native Linux and Windows builds alike.

## Problem

`ExecuteCommandLists` followed by `Signal` on the same queue gives the fence worker two entries for the same submission-timeline value. One releases the command allocators and the other signals the D3D12 fence. The worker calls `vkWaitSemaphores` for each. The first call sleeps until the GPU finishes. The second returns at once, but it is still a full driver call and syscall, made after completion and before the fence is signalled and the waiting thread is woken.

## Change

The worker already records each successful wait on the queue's submission timeline in `cpu_observed_timeline_value`, with release ordering. It now reads that value with acquire ordering and skips the call when the requested value on the same timeline has already been observed.

A timeline semaphore holds one increasing counter. Once a successful wait has seen value V, every value up to V has been reached, along with the GPU work and memory effects signalled at those values. `resource.c` already relies on the same field for the same conclusion. Everything after the wait runs unchanged: callbacks, debug-ring and QA kicks, and fault polling. Waits on other semaphores, and the first wait for each value, are also unchanged.
